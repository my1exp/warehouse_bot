from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

def menu_keyboard() -> InlineKeyboardMarkup:
    """
    Главное меню (2 кнопки в строке)
    """
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Управление", callback_data="menu_categories"),
                InlineKeyboardButton(text="Добавить товар", callback_data="menu_add_product"),
            ],
            [
                InlineKeyboardButton(text="Удалить товар", callback_data="menu_delete_product"),
                InlineKeyboardButton(text="Проверить остатки", callback_data="menu_check_stock"),
            ],
        ]
    )

def categories_manage_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Добавить категорию", callback_data="cat_add"),
                InlineKeyboardButton(text="Удалить категорию", callback_data="cat_delete"),
            ],
            [
                InlineKeyboardButton(text="Добавить подкатегорию", callback_data="sub_add"),
                InlineKeyboardButton(text="Удалить подкатегорию", callback_data="sub_delete"),
            ],
            [
                InlineKeyboardButton(text="Назад в меню", callback_data="back_menu"),
            ],
        ]
    )

def check_stock_keyboard() -> InlineKeyboardMarkup:
    """
    Меню проверки остатков (2 кнопки в строке)
    """
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="По категории", callback_data="stock_by_category"),
                InlineKeyboardButton(text="По всем", callback_data="stock_all"),
            ],
            [
                InlineKeyboardButton(text="Назад в меню", callback_data="back_menu"),
            ],
        ]
    )