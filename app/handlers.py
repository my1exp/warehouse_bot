from __future__ import annotations
from datetime import datetime
from io import BytesIO
from typing import Optional
from aiogram import Router, F
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import (
    Message,
    CallbackQuery,
    BufferedInputFile,
    InlineKeyboardButton,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select, func
from .keyboards import menu_keyboard, categories_manage_keyboard, check_stock_keyboard
from .db import get_session
from .models import (
    User,
    Category,
    Subcategory,
    Product,
    Stock,
    InventoryHistory,
)

router = Router()


# ======================
# ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ
# ======================
def make_stocks_filename(suffix: Optional[str] = None) -> str:
    today = datetime.now().strftime("%Y-%m-%d")
    if suffix:
        return f"stocks_{suffix}_{today}.xlsx"
    return f"stocks_{today}.xlsx"


async def get_or_create_user(telegram_id: int, username: Optional[str]) -> User:
    async with get_session() as session:
        res = await session.execute(
            select(User).where(User.telegram_id == telegram_id)
        )
        user = res.scalar_one_or_none()
        
        if user is None:
            user = User(
                telegram_id=telegram_id,
                username=username or "",
            )
            session.add(user)
            await session.commit()
            await session.refresh(user)
        else:
            new_username = username or ""
            if user.username != new_username:
                user.username = new_username
                await session.commit()

        return user


# =========
# СОСТОЯНИЯ
# =========
class AddCategory(StatesGroup):
    enter_name = State()

class DeleteCategory(StatesGroup):
    choose_category = State()
    confirm = State()

class AddSubcategory(StatesGroup):
    choose_category = State()
    enter_name = State()

class DeleteSubcategory(StatesGroup):
    choose_category = State()
    choose_subcategory = State()
    confirm = State()

class AddProduct(StatesGroup):
    choose_mode = State()
    enter_name = State()
    choose_category = State()
    choose_subcategory = State()
    enter_quantity = State()
    choose_existing_product = State()  # ДОБАВЛЕНО СОСТОЯНИЕ

class DeleteProduct(StatesGroup):
    choose_product = State()
    confirm = State()

class CheckStock(StatesGroup):
    choose_category = State()


# =========
# ГЛОБАЛЬНЫЙ ОБРАБОТЧИК ОТМЕНЫ
# =========
@router.message(Command("cancel"))
@router.callback_query(F.data == "cancel")
async def cancel_handler(message_or_callback: Message | CallbackQuery, state: FSMContext):
    current_state = await state.get_state()
    if current_state is None:
        if isinstance(message_or_callback, CallbackQuery):
            await message_or_callback.answer()
            await message_or_callback.message.answer("Нет активных операций для отмены.")
        else:
            await message_or_callback.answer("Нет активных операций для отмены.")
        return

    await state.clear()
    
    if isinstance(message_or_callback, CallbackQuery):
        await message_or_callback.answer()
        try:
            await message_or_callback.message.edit_text(
                "❌ Операция отменена. Возврат в главное меню:",
                reply_markup=menu_keyboard(),
            )
        except:
            await message_or_callback.message.answer(
                "❌ Операция отменена. Возврат в главное меню:",
                reply_markup=menu_keyboard(),
            )
    else:
        await message_or_callback.answer(
            "❌ Операция отменена. Возврат в главное меню:",
            reply_markup=menu_keyboard(),
        )


# =========
# /start и whoiam
# =========
@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    await get_or_create_user(message.from_user.id, message.from_user.username)
    await message.answer(
        "Главное меню:",
        reply_markup=menu_keyboard(),
    )


@router.message(Command("whoiam"))
async def whoiam(message: Message):
    user = message.from_user
    if user.username:
        text = (
            "Информация о тебе:\n"
            f"ID: {user.id}\n"
            f"Username: @{user.username}"
        )
    else:
        text = (
            "Информация о тебе:\n"
            f"ID: {user.id}\n"
            f"Username: (нет)\n"
            f"Имя: {user.first_name or ''} {user.last_name or ''}".strip()
        )
    await message.answer(text)


# =========
# ГЛАВНОЕ МЕНЮ
# =========
@router.callback_query(F.data == "back_menu")
async def back_menu_cb(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        "Главное меню:",
        reply_markup=menu_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data == "menu_categories")
async def menu_categories_cb(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        "Управление категориями и подкатегориями:",
        reply_markup=categories_manage_keyboard(),
    )
    await callback.answer()


# =====================
# КАТЕГОРИИ / ПОДКАТЕГОРИИ
# =====================
# --- добавление категории ---
@router.callback_query(F.data == "cat_add")
async def cat_add_start(callback: CallbackQuery, state: FSMContext):
    await state.set_state(AddCategory.enter_name)
    kb = InlineKeyboardBuilder()
    kb.button(text="❌ Отмена", callback_data="cancel")
    await callback.message.edit_text(
        "Введи название новой категории:",
        reply_markup=kb.as_markup()
    )
    await callback.answer()


@router.message(AddCategory.enter_name)
async def cat_add_enter_name(message: Message, state: FSMContext):
    name = message.text.strip()
    if not name:
        kb = InlineKeyboardBuilder()
        kb.button(text="❌ Отмена", callback_data="cancel")
        await message.answer(
            "Название не может быть пустым, введи ещё раз:",
            reply_markup=kb.as_markup()
        )
        return

    async with get_session() as session:
        session.add(Category(name=name))
        await session.commit()

    await state.clear()
    await message.answer(
        f"Категория «{name}» добавлена.",
        reply_markup=categories_manage_keyboard(),
    )


# --- удаление категории ---
@router.callback_query(F.data == "cat_delete")
async def cat_delete_start(callback: CallbackQuery, state: FSMContext):
    async with get_session() as session:
        res = await session.execute(select(Category).order_by(Category.name))
        categories = res.scalars().all()
    
    if not categories:
        kb = InlineKeyboardBuilder()
        kb.button(text="❌ Отмена", callback_data="cancel")
        await callback.message.edit_text(
            "Категорий нет.",
            reply_markup=kb.as_markup(),
        )
        await callback.answer()
        return

    kb = InlineKeyboardBuilder()
    for i in range(0, len(categories), 2):
        row_buttons = [
            InlineKeyboardButton(text=categories[i].name, callback_data=f"delcat_{categories[i].id}")
        ]
        if i + 1 < len(categories):
            row_buttons.append(
                InlineKeyboardButton(text=categories[i+1].name, callback_data=f"delcat_{categories[i+1].id}")
            )
        kb.row(*row_buttons)
    
    kb.row(
        InlineKeyboardButton(text="⬅ Назад", callback_data="back_menu"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")
    )

    await state.set_state(DeleteCategory.choose_category)
    await callback.message.edit_text(
        "Выбери категорию для удаления:",
        reply_markup=kb.as_markup(),
    )
    await callback.answer()


@router.callback_query(DeleteCategory.choose_category, F.data.startswith("delcat_"))
async def cat_delete_choose(callback: CallbackQuery, state: FSMContext):
    cat_id = int(callback.data.split("_")[-1])
    async with get_session() as session:
        res = await session.execute(
            select(Category).where(Category.id == cat_id)
        )
        category = res.scalar_one_or_none()

    if not category:
        await state.clear()
        await callback.message.edit_text(
            "Категория не найдена.",
            reply_markup=categories_manage_keyboard(),
        )
        await callback.answer()
        return

    await state.update_data(category_id=cat_id)
    kb = InlineKeyboardBuilder()
    kb.button(text="Удалить", callback_data="delcat_confirm")
    kb.button(text="Отмена", callback_data="delcat_cancel")
    kb.adjust(2)

    await state.set_state(DeleteCategory.confirm)
    await callback.message.edit_text(
        f"Точно удалить категорию «{category.name}» вместе с товарами?",
        reply_markup=kb.as_markup(),
    )
    await callback.answer()


@router.callback_query(DeleteCategory.confirm, F.data == "delcat_cancel")
async def cat_delete_cancel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        "Удаление отменено.",
        reply_markup=categories_manage_keyboard(),
    )
    await callback.answer()


@router.callback_query(DeleteCategory.confirm, F.data == "delcat_confirm")
async def cat_delete_confirm(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    cat_id = data["category_id"]
    async with get_session() as session:
        res = await session.execute(
            select(Category).where(Category.id == cat_id)
        )
        category = res.scalar_one_or_none()
        if category:
            await session.delete(category)
            await session.commit()

    await state.clear()
    await callback.message.edit_text(
        "Категория удалена.",
        reply_markup=categories_manage_keyboard(),
    )
    await callback.answer()


# --- добавление подкатегории ---
@router.callback_query(F.data == "sub_add")
async def sub_add_start(callback: CallbackQuery, state: FSMContext):
    async with get_session() as session:
        res = await session.execute(select(Category).order_by(Category.name))
        categories = res.scalars().all()
    
    if not categories:
        kb = InlineKeyboardBuilder()
        kb.button(text="❌ Отмена", callback_data="cancel")
        await callback.message.edit_text(
            "Категорий нет, сначала создай категорию.",
            reply_markup=kb.as_markup(),
        )
        await callback.answer()
        return

    kb = InlineKeyboardBuilder()
    for i in range(0, len(categories), 2):
        row_buttons = [
            InlineKeyboardButton(text=categories[i].name, callback_data=f"subadd_cat_{categories[i].id}")
        ]
        if i + 1 < len(categories):
            row_buttons.append(
                InlineKeyboardButton(text=categories[i+1].name, callback_data=f"subadd_cat_{categories[i+1].id}")
            )
        kb.row(*row_buttons)
    
    kb.row(
        InlineKeyboardButton(text="⬅ Назад", callback_data="back_menu"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")
    )

    await state.set_state(AddSubcategory.choose_category)
    await callback.message.edit_text(
        "Выбери категорию, куда добавить подкатегорию:",
        reply_markup=kb.as_markup(),
    )
    await callback.answer()


@router.callback_query(AddSubcategory.choose_category, F.data.startswith("subadd_cat_"))
async def sub_add_choose_category(callback: CallbackQuery, state: FSMContext):
    cat_id = int(callback.data.split("_")[-1])
    await state.update_data(category_id=cat_id)
    kb = InlineKeyboardBuilder()
    kb.button(text="❌ Отмена", callback_data="cancel")
    await state.set_state(AddSubcategory.enter_name)
    await callback.message.edit_text(
        "Введи название новой подкатегории:",
        reply_markup=kb.as_markup()
    )
    await callback.answer()


@router.message(AddSubcategory.enter_name)
async def sub_add_enter_name(message: Message, state: FSMContext):
    name = message.text.strip()
    if not name:
        kb = InlineKeyboardBuilder()
        kb.button(text="❌ Отмена", callback_data="cancel")
        await message.answer(
            "Название не может быть пустым, введи ещё раз:",
            reply_markup=kb.as_markup()
        )
        return
    
    data = await state.get_data()
    cat_id = data["category_id"]

    async with get_session() as session:
        session.add(Subcategory(name=name, category_id=cat_id))
        await session.commit()

    await state.clear()
    await message.answer(
        f"Подкатегория «{name}» добавлена.",
        reply_markup=categories_manage_keyboard(),
    )


# --- удаление подкатегории ---
@router.callback_query(F.data == "sub_delete")
async def sub_delete_start(callback: CallbackQuery, state: FSMContext):
    async with get_session() as session:
        res = await session.execute(select(Category).order_by(Category.name))
        categories = res.scalars().all()
    
    if not categories:
        kb = InlineKeyboardBuilder()
        kb.button(text="❌ Отмена", callback_data="cancel")
        await callback.message.edit_text(
            "Категорий нет.",
            reply_markup=kb.as_markup(),
        )
        await callback.answer()
        return

    kb = InlineKeyboardBuilder()
    for i in range(0, len(categories), 2):
        row_buttons = [
            InlineKeyboardButton(text=categories[i].name, callback_data=f"subdel_cat_{categories[i].id}")
        ]
        if i + 1 < len(categories):
            row_buttons.append(
                InlineKeyboardButton(text=categories[i+1].name, callback_data=f"subdel_cat_{categories[i+1].id}")
            )
        kb.row(*row_buttons)
    
    kb.row(
        InlineKeyboardButton(text="⬅ Назад", callback_data="back_menu"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")
    )

    await state.set_state(DeleteSubcategory.choose_category)
    await callback.message.edit_text(
        "Выбери категорию, из которой удалить подкатегорию:",
        reply_markup=kb.as_markup(),
    )
    await callback.answer()


@router.callback_query(DeleteSubcategory.choose_category, F.data.startswith("subdel_cat_"))
async def sub_delete_choose_category(callback: CallbackQuery, state: FSMContext):
    cat_id = int(callback.data.split("_")[-1])
    await state.update_data(category_id=cat_id)
    async with get_session() as session:
        res = await session.execute(
            select(Subcategory)
            .where(Subcategory.category_id == cat_id)
            .order_by(Subcategory.name)
        )
        subs = res.scalars().all()

    if not subs:
        await state.clear()
        kb = InlineKeyboardBuilder()
        kb.button(text="❌ Отмена", callback_data="cancel")
        await callback.message.edit_text(
            "В этой категории нет подкатегорий.",
            reply_markup=kb.as_markup(),
        )
        await callback.answer()
        return

    kb = InlineKeyboardBuilder()
    for i in range(0, len(subs), 2):
        row_buttons = [
            InlineKeyboardButton(text=subs[i].name, callback_data=f"subdel_sub_{subs[i].id}")
        ]
        if i + 1 < len(subs):
            row_buttons.append(
                InlineKeyboardButton(text=subs[i+1].name, callback_data=f"subdel_sub_{subs[i+1].id}")
            )
        kb.row(*row_buttons)
    
    kb.row(
        InlineKeyboardButton(text="⬅ Назад", callback_data="sub_delete"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")
    )

    await state.set_state(DeleteSubcategory.choose_subcategory)
    await callback.message.edit_text(
        "Выбери подкатегорию для удаления:",
        reply_markup=kb.as_markup(),
    )
    await callback.answer()


@router.callback_query(DeleteSubcategory.choose_subcategory, F.data.startswith("subdel_sub_"))
async def sub_delete_choose_sub(callback: CallbackQuery, state: FSMContext):
    sub_id = int(callback.data.split("_")[-1])
    await state.update_data(subcategory_id=sub_id)
    async with get_session() as session:
        res = await session.execute(
            select(Subcategory).where(Subcategory.id == sub_id)
        )
        sub = res.scalar_one_or_none()

    if not sub:
        await state.clear()
        await callback.message.edit_text(
            "Подкатегория не найдена.",
            reply_markup=categories_manage_keyboard(),
        )
        await callback.answer()
        return

    kb = InlineKeyboardBuilder()
    kb.button(text="Удалить", callback_data="subdel_confirm")
    kb.button(text="Отмена", callback_data="subdel_cancel")
    kb.adjust(2)

    await state.set_state(DeleteSubcategory.confirm)
    await callback.message.edit_text(
        f"Точно удалить подкатегорию «{sub.name}»?",
        reply_markup=kb.as_markup(),
    )
    await callback.answer()


@router.callback_query(DeleteSubcategory.confirm, F.data == "subdel_cancel")
async def sub_delete_cancel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        "Удаление отменено.",
        reply_markup=categories_manage_keyboard(),
    )
    await callback.answer()


@router.callback_query(DeleteSubcategory.confirm, F.data == "subdel_confirm")
async def sub_delete_confirm(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    sub_id = data["subcategory_id"]
    async with get_session() as session:
        res = await session.execute(
            select(Subcategory).where(Subcategory.id == sub_id)
        )
        sub = res.scalar_one_or_none()
        if sub:
            await session.delete(sub)
            await session.commit()

    await state.clear()
    await callback.message.edit_text(
        "Подкатегория удалена.",
        reply_markup=categories_manage_keyboard(),
    )
    await callback.answer()


# =========
# ДОБАВЛЕНИЕ / ИЗМЕНЕНИЕ ТОВАРА
# =========
@router.callback_query(F.data == "menu_add_product")
async def add_product_start(callback: CallbackQuery, state: FSMContext):
    kb = InlineKeyboardBuilder()
    kb.button(text="Новый товар", callback_data="addprod_new")
    kb.button(text="Существующий товар", callback_data="addprod_existing")
    kb.button(text="❌ Отмена", callback_data="cancel")
    kb.adjust(2, 1)
    
    await state.set_state(AddProduct.choose_mode)
    await callback.message.edit_text(
        "Добавление товара:",
        reply_markup=kb.as_markup(),
    )
    await callback.answer()


@router.callback_query(AddProduct.choose_mode, F.data == "addprod_back_to_menu")
async def addprod_back_to_menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        "Главное меню:",
        reply_markup=menu_keyboard(),
    )
    await callback.answer()


# --- новый товар ---
@router.callback_query(AddProduct.choose_mode, F.data == "addprod_new")
async def add_product_new(callback: CallbackQuery, state: FSMContext):
    kb = InlineKeyboardBuilder()
    kb.button(text="❌ Отмена", callback_data="cancel")
    await state.set_state(AddProduct.enter_name)
    await callback.message.edit_text(
        "Введи название нового товара:",
        reply_markup=kb.as_markup()
    )
    await callback.answer()


@router.message(AddProduct.enter_name)
async def add_product_enter_name(message: Message, state: FSMContext):
    name = message.text.strip()
    if not name:
        kb = InlineKeyboardBuilder()
        kb.button(text="❌ Отмена", callback_data="cancel")
        await message.answer(
            "Название не может быть пустым, введи ещё раз:",
            reply_markup=kb.as_markup()
        )
        return
    
    await state.update_data(name=name)

    async with get_session() as session:
        res = await session.execute(select(Category).order_by(Category.name))
        categories = res.scalars().all()

    if not categories:
        await state.clear()
        kb = InlineKeyboardBuilder()
        kb.button(text="❌ Отмена", callback_data="cancel")
        await message.answer(
            "Нет категорий. Сначала создай категорию.",
            reply_markup=kb.as_markup(),
        )
        return

    kb = InlineKeyboardBuilder()
    for i in range(0, len(categories), 2):
        row_buttons = [
            InlineKeyboardButton(text=categories[i].name, callback_data=f"addprod_cat_{categories[i].id}")
        ]
        if i + 1 < len(categories):
            row_buttons.append(
                InlineKeyboardButton(text=categories[i+1].name, callback_data=f"addprod_cat_{categories[i+1].id}")
            )
        kb.row(*row_buttons)
    
    kb.row(
        InlineKeyboardButton(text="⬅ Назад", callback_data="addprod_back_to_mode"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")
    )

    await state.set_state(AddProduct.choose_category)
    await message.answer(
        f"Товар: «{name}»\nВыбери категорию:",
        reply_markup=kb.as_markup(),
    )


@router.callback_query(AddProduct.choose_category, F.data == "addprod_back_to_mode")
async def addprod_back_to_mode(callback: CallbackQuery, state: FSMContext):
    kb = InlineKeyboardBuilder()
    kb.button(text="Новый товар", callback_data="addprod_new")
    kb.button(text="Существующий товар", callback_data="addprod_existing")
    kb.button(text="❌ Отмена", callback_data="cancel")
    kb.adjust(2, 1)
    
    await state.set_state(AddProduct.choose_mode)
    await callback.message.edit_text(
        "Добавление товара:",
        reply_markup=kb.as_markup(),
    )
    await callback.answer()


@router.callback_query(AddProduct.choose_category, F.data.startswith("addprod_cat_"))
async def add_product_choose_category(callback: CallbackQuery, state: FSMContext):
    cat_id = int(callback.data.split("_")[-1])
    await state.update_data(category_id=cat_id)
    
    async with get_session() as session:
        res = await session.execute(
            select(Subcategory)
            .where(Subcategory.category_id == cat_id)
            .order_by(Subcategory.name)
        )
        subs = res.scalars().all()

    kb = InlineKeyboardBuilder()
    
    if subs:
        for i in range(0, len(subs), 2):
            row_buttons = [
                InlineKeyboardButton(text=subs[i].name, callback_data=f"addprod_sub_{subs[i].id}")
            ]
            if i + 1 < len(subs):
                row_buttons.append(
                    InlineKeyboardButton(text=subs[i+1].name, callback_data=f"addprod_sub_{subs[i+1].id}")
                )
            kb.row(*row_buttons)
        
        kb.row(InlineKeyboardButton(text="Без подкатегории", callback_data="addprod_sub_none"))
    else:
        kb.row(InlineKeyboardButton(text="Продолжить без подкатегории", callback_data="addprod_sub_none"))
    
    kb.row(
        InlineKeyboardButton(text="⬅ Назад", callback_data="addprod_back_to_category"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")
    )

    await state.set_state(AddProduct.choose_subcategory)
    await callback.message.edit_text(
        "Выбери подкатегорию (или продолжи без неё):",
        reply_markup=kb.as_markup(),
    )
    await callback.answer()


@router.callback_query(AddProduct.choose_subcategory, F.data == "addprod_back_to_category")
@router.callback_query(AddProduct.enter_quantity, F.data == "addprod_back_to_category")
async def addprod_back_to_category(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    name = data.get("name")
    
    async with get_session() as session:
        res = await session.execute(select(Category).order_by(Category.name))
        categories = res.scalars().all()

    if not categories:
        await state.clear()
        await callback.message.edit_text(
            "Нет категорий. Сначала создай категорию.",
            reply_markup=menu_keyboard(),
        )
        await callback.answer()
        return

    kb = InlineKeyboardBuilder()
    for i in range(0, len(categories), 2):
        row_buttons = [
            InlineKeyboardButton(text=categories[i].name, callback_data=f"addprod_cat_{categories[i].id}")
        ]
        if i + 1 < len(categories):
            row_buttons.append(
                InlineKeyboardButton(text=categories[i+1].name, callback_data=f"addprod_cat_{categories[i+1].id}")
            )
        kb.row(*row_buttons)
    
    kb.row(
        InlineKeyboardButton(text="⬅ Назад", callback_data="addprod_back_to_mode"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")
    )

    await state.set_state(AddProduct.choose_category)
    await callback.message.edit_text(
        f"Товар: «{name}»\nВыбери категорию:",
        reply_markup=kb.as_markup(),
    )
    await callback.answer()


@router.callback_query(AddProduct.choose_subcategory, F.data.startswith("addprod_sub_"))
async def add_product_choose_subcategory(callback: CallbackQuery, state: FSMContext):
    if callback.data == "addprod_sub_none":
        sub_id = None
    else:
        sub_id = int(callback.data.split("_")[-1])
    
    await state.update_data(subcategory_id=sub_id)
    await state.set_state(AddProduct.enter_quantity)

    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="⬅ Назад", callback_data="addprod_back_to_category"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")
    )

    await callback.message.edit_text(
        "Введи количество (целое число):",
        reply_markup=kb.as_markup(),
    )
    await callback.answer()


# --- существующий товар ---
@router.callback_query(AddProduct.choose_mode, F.data == "addprod_existing")
async def add_existing_start(callback: CallbackQuery, state: FSMContext):
    async with get_session() as session:
        res = await session.execute(
            select(Product).order_by(Product.name)
        )
        products = res.scalars().all()
    
    if not products:
        await state.clear()
        kb = InlineKeyboardBuilder()
        kb.button(text="❌ Отмена", callback_data="cancel")
        await callback.message.edit_text(
            "Товаров пока нет. Сначала добавь новый товар.",
            reply_markup=kb.as_markup(),
        )
        await callback.answer()
        return

    kb = InlineKeyboardBuilder()
    for i in range(0, len(products), 2):
        row_buttons = [
            InlineKeyboardButton(text=products[i].name, callback_data=f"addexist_prod_{products[i].id}")
        ]
        if i + 1 < len(products):
            row_buttons.append(
                InlineKeyboardButton(text=products[i+1].name, callback_data=f"addexist_prod_{products[i+1].id}")
            )
        kb.row(*row_buttons)
    
    kb.row(
        InlineKeyboardButton(text="⬅ Назад", callback_data="addprod_back_to_mode"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")
    )

    await state.set_state(AddProduct.choose_existing_product)
    await callback.message.edit_text(
        "Выбери товар, которому изменить остаток:",
        reply_markup=kb.as_markup(),
    )
    await callback.answer()


@router.callback_query(AddProduct.choose_existing_product, F.data == "addprod_back_to_mode")
async def addprod_back_to_mode_from_existing(callback: CallbackQuery, state: FSMContext):
    kb = InlineKeyboardBuilder()
    kb.button(text="Новый товар", callback_data="addprod_new")
    kb.button(text="Существующий товар", callback_data="addprod_existing")
    kb.button(text="❌ Отмена", callback_data="cancel")
    kb.adjust(2, 1)
    
    await state.set_state(AddProduct.choose_mode)
    await callback.message.edit_text(
        "Добавление товара:",
        reply_markup=kb.as_markup(),
    )
    await callback.answer()


@router.callback_query(AddProduct.choose_existing_product, F.data.startswith("addexist_prod_"))
async def add_existing_choose_product(callback: CallbackQuery, state: FSMContext):
    prod_id = int(callback.data.split("_")[-1])
    await state.update_data(existing_product_id=prod_id)
    await state.set_state(AddProduct.enter_quantity)

    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="⬅ Назад", callback_data="addprod_back_to_existing_list"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")
    )

    await callback.message.edit_text(
        "Введи изменение количества (можно отрицательное число):",
        reply_markup=kb.as_markup(),
    )
    await callback.answer()


@router.callback_query(AddProduct.enter_quantity, F.data == "addprod_back_to_existing_list")
async def addprod_back_to_existing_list(callback: CallbackQuery, state: FSMContext):
    async with get_session() as session:
        res = await session.execute(select(Product).order_by(Product.name))
        products = res.scalars().all()
    
    if not products:
        await state.clear()
        await callback.message.edit_text(
            "Товаров пока нет. Сначала добавь новый товар.",
            reply_markup=menu_keyboard(),
        )
        await callback.answer()
        return

    kb = InlineKeyboardBuilder()
    for i in range(0, len(products), 2):
        row_buttons = [
            InlineKeyboardButton(text=products[i].name, callback_data=f"addexist_prod_{products[i].id}")
        ]
        if i + 1 < len(products):
            row_buttons.append(
                InlineKeyboardButton(text=products[i+1].name, callback_data=f"addexist_prod_{products[i+1].id}")
            )
        kb.row(*row_buttons)
    
    kb.row(
        InlineKeyboardButton(text="⬅ Назад", callback_data="addprod_back_to_mode"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")
    )

    await state.set_state(AddProduct.choose_existing_product)
    await callback.message.edit_text(
        "Выбери товар, которому изменить остаток:",
        reply_markup=kb.as_markup(),
    )
    await callback.answer()


# --- общий обработчик количества (новый или существующий товар) ---
@router.message(AddProduct.enter_quantity)
async def add_product_quantity(message: Message, state: FSMContext):
    text = message.text.strip()
    try:
        qty = int(text)
    except ValueError:
        kb = InlineKeyboardBuilder()
        kb.row(
            InlineKeyboardButton(text="⬅ Назад", callback_data="addprod_back_to_category"),
            InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")
        )
        await message.answer(
            "Нужно целое число, введи количество ещё раз:",
            reply_markup=kb.as_markup()
        )
        return
    
    data = await state.get_data()
    existing_prod_id = data.get("existing_product_id")

    async with get_session() as session:
        if existing_prod_id is not None:
            # существующий товар
            res = await session.execute(
                select(Product).where(Product.id == existing_prod_id)
            )
            product = res.scalar_one_or_none()
            if not product:
                await state.clear()
                await message.answer(
                    "Товар не найден.",
                    reply_markup=menu_keyboard(),
                )
                return

            res_stock = await session.execute(
                select(Stock).where(
                    Stock.product_id == product.id,
                    Stock.warehouse == "main",
                )
            )
            stock = res_stock.scalar_one_or_none()
            if stock is None:
                stock = Stock(product_id=product.id, quantity=0, warehouse="main")
                session.add(stock)

            stock.quantity += qty

            user = await get_or_create_user(
                message.from_user.id,
                message.from_user.username,
            )
            hist = InventoryHistory(
                user_id=user.id,
                product_id=product.id,
                warehouse="main",
                delta=qty,
                reason="manual_add",
            )
            session.add(hist)

            await session.commit()

            await state.clear()
            await message.answer(
                f"Остаток товара «{product.name}» изменён на {qty:+d}. "
                f"Текущее количество: {stock.quantity}.",
                reply_markup=menu_keyboard(),
            )
            return

        # новый товар
        name = data.get("name")
        cat_id = data.get("category_id")
        sub_id = data.get("subcategory_id")

        product = Product(
            name=name,
            category_id=cat_id,
            subcategory_id=sub_id,
            sku=None,
        )
        session.add(product)
        await session.flush()
 
        stock = Stock(
            product_id=product.id,
            quantity=qty,
            warehouse="main",
        )
        session.add(stock)

        user = await get_or_create_user(
            message.from_user.id,
            message.from_user.username,
        )
        hist = InventoryHistory(
            user_id=user.id,
            product_id=product.id,
            warehouse="main",
            delta=qty,
            reason="manual_add",
        )
        session.add(hist)

        await session.commit()

    await state.clear()
    await message.answer(
        f"Товар «{name}» добавлен. Количество: {qty}.",
        reply_markup=menu_keyboard(),
    )


# =========
# УДАЛЕНИЕ ТОВАРА
# =========
@router.callback_query(F.data == "menu_delete_product")
async def delete_product_start(callback: CallbackQuery, state: FSMContext):
    async with get_session() as session:
        res = await session.execute(
            select(Product).order_by(Product.name)
        )
        products = res.scalars().all()
    
    if not products:
        await state.clear()
        kb = InlineKeyboardBuilder()
        kb.button(text="❌ Отмена", callback_data="cancel")
        await callback.message.edit_text(
            "Товаров нет.",
            reply_markup=kb.as_markup(),
        )
        await callback.answer()
        return

    kb = InlineKeyboardBuilder()
    for i in range(0, len(products), 2):
        row_buttons = [
            InlineKeyboardButton(text=products[i].name, callback_data=f"delprod_{products[i].id}")
        ]
        if i + 1 < len(products):
            row_buttons.append(
                InlineKeyboardButton(text=products[i+1].name, callback_data=f"delprod_{products[i+1].id}")
            )
        kb.row(*row_buttons)
    
    kb.row(
        InlineKeyboardButton(text="⬅ Назад", callback_data="back_menu"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")
    )

    await state.set_state(DeleteProduct.choose_product)
    await callback.message.edit_text(
        "Выбери товар для удаления:",
        reply_markup=kb.as_markup(),
    )
    await callback.answer()


@router.callback_query(DeleteProduct.choose_product, F.data.startswith("delprod_"))
async def delete_product_choose(callback: CallbackQuery, state: FSMContext):
    prod_id = int(callback.data.split("_")[-1])
    await state.update_data(product_id=prod_id)
    async with get_session() as session:
        res = await session.execute(
            select(Product).where(Product.id == prod_id)
        )
        product = res.scalar_one_or_none()

    if not product:
        await state.clear()
        await callback.message.edit_text(
            "Товар не найден.",
            reply_markup=menu_keyboard(),
        )
        await callback.answer()
        return

    kb = InlineKeyboardBuilder()
    kb.button(text="Удалить", callback_data="delprod_confirm")
    kb.button(text="Отмена", callback_data="delprod_cancel")
    kb.adjust(2)

    await state.set_state(DeleteProduct.confirm)
    await callback.message.edit_text(
        f"Точно удалить товар «{product.name}» вместе с остатками и историей?",
        reply_markup=kb.as_markup(),
    )
    await callback.answer()


@router.callback_query(DeleteProduct.confirm, F.data == "delprod_cancel")
async def delete_product_cancel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        "Удаление отменено.",
        reply_markup=menu_keyboard(),
    )
    await callback.answer()


@router.callback_query(DeleteProduct.confirm, F.data == "delprod_confirm")
async def delete_product_confirm(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    prod_id = data["product_id"]
    async with get_session() as session:
        res = await session.execute(
            select(Product).where(Product.id == prod_id)
        )
        product = res.scalar_one_or_none()
        if product:
            await session.delete(product)
            await session.commit()

    await state.clear()
    await callback.message.edit_text(
        "Товар удалён.",
        reply_markup=menu_keyboard(),
    )
    await callback.answer()


# =========
# ПРОВЕРКА ОСТАТКОВ
# =========
@router.callback_query(F.data == "menu_check_stock")
async def check_stock_menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        "Проверка остатков:",
        reply_markup=check_stock_keyboard(),
    )
    await callback.answer()


# --- По всем товарам ---
@router.callback_query(F.data == "stock_all")
async def stock_all(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    async with get_session() as session:
        res = await session.execute(
            select(
                Product.id,
                Product.name,
                Category.name.label("category"),
                Subcategory.name.label("subcategory"),
                func.coalesce(func.sum(Stock.quantity), 0).label("quantity"),
            )
            .select_from(Product)
            .join(Category, Product.category_id == Category.id)
            .outerjoin(Subcategory, Product.subcategory_id == Subcategory.id)
            .outerjoin(Stock, Product.id == Stock.product_id)
            .group_by(Product.id, Product.name, Category.name, Subcategory.name)
            .order_by(Product.name)
        )
        stocks_data = res.all()

        res_hist = await session.execute(
            select(
                InventoryHistory.created_at,
                User.username,
                Product.name,
                InventoryHistory.delta,
                InventoryHistory.reason,
            )
            .join(User, InventoryHistory.user_id == User.id)
            .join(Product, InventoryHistory.product_id == Product.id)
        )
        history_data = res_hist.all()

        res_summary = await session.execute(
            select(
                Category.name,
                func.count(Product.id).label("products_count"),
                func.coalesce(func.sum(Stock.quantity), 0).label("total_qty"),
            )
            .select_from(Category)
            .outerjoin(Product, Category.id == Product.category_id)
            .outerjoin(Stock, Product.id == Stock.product_id)
            .group_by(Category.name)
            .order_by(Category.name)
        )
        summary_data = res_summary.all()

    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment

    wb = Workbook()

    ws1 = wb.active
    ws1.title = "Остатки"
    headers1 = ["ID", "Товар", "Категория", "Подкатегория", "Количество"]
    ws1.append(headers1)

    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")

    for cell in ws1[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for row in stocks_data:
        ws1.append([row.id, row.name, row.category, row.subcategory or "-", row.quantity])

    ws1.column_dimensions["A"].width = 8
    ws1.column_dimensions["B"].width = 25
    ws1.column_dimensions["C"].width = 20
    ws1.column_dimensions["D"].width = 20
    ws1.column_dimensions["E"].width = 12

    ws2 = wb.create_sheet("История")
    headers2 = ["Дата/Время", "Пользователь", "Товар", "Изменение", "Причина"]
    ws2.append(headers2)

    for cell in ws2[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for row in history_data:
        ws2.append([
            row.created_at.strftime("%Y-%m-%d %H:%M:%S"),
            row.username or "",
            row.name,
            f"{row.delta:+d}",
            row.reason,
        ])

    ws2.column_dimensions["A"].width = 20
    ws2.column_dimensions["B"].width = 20
    ws2.column_dimensions["C"].width = 25
    ws2.column_dimensions["D"].width = 12
    ws2.column_dimensions["E"].width = 20

    ws3 = wb.create_sheet("Сводка")
    headers3 = ["Категория", "Товаров", "Общее количество"]
    ws3.append(headers3)

    for cell in ws3[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for row in summary_data:
        ws3.append([row.name, row.products_count, row.total_qty])

    ws3.column_dimensions["A"].width = 25
    ws3.column_dimensions["B"].width = 12
    ws3.column_dimensions["C"].width = 18

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)

    binary = buf.getvalue()
    input_file = BufferedInputFile(binary, filename=make_stocks_filename())

    await callback.message.answer_document(
        document=input_file,
        caption="Выгрузка остатков в Excel с историей и сводкой по категориям.",
    )

    await callback.message.answer(
        "Главное меню:",
        reply_markup=menu_keyboard(),
    )
    await callback.answer()


# --- По категории ---
@router.callback_query(F.data == "stock_by_category")
async def stock_by_category(callback: CallbackQuery, state: FSMContext):
    async with get_session() as session:
        res = await session.execute(select(Category).order_by(Category.name))
        categories = res.scalars().all()
    
    if not categories:
        await callback.message.edit_text(
            "Категорий нет.",
            reply_markup=menu_keyboard(),
        )
        await callback.answer()
        return

    kb = InlineKeyboardBuilder()
    for i in range(0, len(categories), 2):
        row_buttons = [
            InlineKeyboardButton(text=categories[i].name, callback_data=f"stock_cat_{categories[i].id}")
        ]
        if i + 1 < len(categories):
            row_buttons.append(
                InlineKeyboardButton(text=categories[i+1].name, callback_data=f"stock_cat_{categories[i+1].id}")
            )
        kb.row(*row_buttons)
    
    kb.row(
        InlineKeyboardButton(text="⬅ Назад", callback_data="menu_check_stock"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")
    )

    await state.set_state(CheckStock.choose_category)
    await callback.message.edit_text(
        "Выбери категорию:",
        reply_markup=kb.as_markup(),
    )
    await callback.answer()


@router.callback_query(CheckStock.choose_category, F.data.startswith("stock_cat_"))
async def stock_by_category_selected(callback: CallbackQuery, state: FSMContext):
    cat_id = int(callback.data.split("_")[-1])
    await state.clear()
    async with get_session() as session:
        res_cat = await session.execute(
            select(Category).where(Category.id == cat_id)
        )
        category = res_cat.scalar_one_or_none()
        if not category:
            await callback.message.edit_text(
                "Категория не найдена.",
                reply_markup=menu_keyboard(),
            )
            await callback.answer()
            return

        res = await session.execute(
            select(
                Product.id,
                Product.name,
                Subcategory.name.label("subcategory"),
                func.coalesce(func.sum(Stock.quantity), 0).label("quantity"),
            )
            .select_from(Product)
            .where(Product.category_id == cat_id)
            .outerjoin(Subcategory, Product.subcategory_id == Subcategory.id)
            .outerjoin(Stock, Product.id == Stock.product_id)
            .group_by(Product.id, Product.name, Subcategory.name)
            .order_by(Product.name)
        )
        stocks_data = res.all()

        res_hist = await session.execute(
            select(
                InventoryHistory.created_at,
                User.username,
                Product.name,
                InventoryHistory.delta,
                InventoryHistory.reason,
            )
            .join(User, InventoryHistory.user_id == User.id)
            .join(Product, InventoryHistory.product_id == Product.id)
            .where(Product.category_id == cat_id)
            .order_by(InventoryHistory.created_at.desc())
        )
        history_data = res_hist.all()

        res_summary = await session.execute(
            select(
                func.coalesce(Subcategory.name, "Без подкатегории").label("subcategory"),
                func.count(Product.id).label("products_count"),
                func.coalesce(func.sum(Stock.quantity), 0).label("total_qty"),
            )
            .select_from(Product)
            .where(Product.category_id == cat_id)
            .outerjoin(Subcategory, Product.subcategory_id == Subcategory.id)
            .outerjoin(Stock, Product.id == Stock.product_id)
            .group_by(Subcategory.id, Subcategory.name)
            .order_by(Subcategory.name)
        )
        summary_data = res_summary.all()

    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment

    wb = Workbook()

    ws1 = wb.active
    ws1.title = "Остатки"
    headers1 = ["ID", "Товар", "Подкатегория", "Количество"]
    ws1.append(headers1)

    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")

    for cell in ws1[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for row in stocks_data:
        ws1.append([row.id, row.name, row.subcategory or "-", row.quantity])

    ws1.column_dimensions["A"].width = 8
    ws1.column_dimensions["B"].width = 25
    ws1.column_dimensions["C"].width = 20
    ws1.column_dimensions["D"].width = 12

    ws2 = wb.create_sheet("История")
    headers2 = ["Дата/Время", "Пользователь", "Товар", "Изменение", "Причина"]
    ws2.append(headers2)

    for cell in ws2[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for row in history_data:
        ws2.append([
            row.created_at.strftime("%Y-%m-%d %H:%M:%S"),
            row.username or "",
            row.name,
            f"{row.delta:+d}",
            row.reason,
        ])

    ws2.column_dimensions["A"].width = 20
    ws2.column_dimensions["B"].width = 20
    ws2.column_dimensions["C"].width = 25
    ws2.column_dimensions["D"].width = 12
    ws2.column_dimensions["E"].width = 20

    ws3 = wb.create_sheet("По подкатегориям")
    headers3 = ["Подкатегория", "Товаров", "Общее количество"]
    ws3.append(headers3)

    for cell in ws3[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for row in summary_data:
        ws3.append([row.subcategory, row.products_count, row.total_qty])

    ws3.column_dimensions["A"].width = 25
    ws3.column_dimensions["B"].width = 12
    ws3.column_dimensions["C"].width = 18

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)

    binary = buf.getvalue()
    safe_category = category.name.replace(" ", "_")
    input_file = BufferedInputFile(
        binary,
        filename=make_stocks_filename(suffix=safe_category),
    )

    await callback.message.answer_document(
        document=input_file,
        caption=f"Выгрузка остатков по категории «{category.name}» с историей и сводкой по подкатегориям.",
    )

    await callback.message.answer(
        "Главное меню:",
        reply_markup=menu_keyboard(),
    )
    await callback.answer()