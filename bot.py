import os
import asyncio
import aiohttp
import time
from typing import Optional

from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.client.default import DefaultBotProperties

from config import API_TOKEN, ADMIN_ID
from database import init_db, get_user, update_balance
import cryptobot_api

ADMIN_ID = 778915205

RUB_RATE_FILE = "rub_rate.txt"


def get_rub_rate() -> float:
    """Читает текущий курс USD→RUB из файла."""
    if not os.path.isfile(RUB_RATE_FILE):
        return 100  # дефолт
    try:
        with open(RUB_RATE_FILE, "r") as f:
            return float(f.read().strip())
    except:
        return 100


def set_rub_rate(rate: float):
    """Записывает курс USD→RUB в файл."""
    with open(RUB_RATE_FILE, "w") as f:
        f.write(str(rate))


def usd_to_rub(usd: float) -> int:
    """Конвертация USD → RUB по установленному курсу."""
    rate = get_rub_rate()
    return int(usd * rate)

# -------------------------
# БАЗОВЫЕ НАСТРОЙКИ
# -------------------------

bot = Bot(
    token=API_TOKEN,
    default=DefaultBotProperties(parse_mode="HTML")
)

dp = Dispatcher()

BASE_PATH = "Tovari"   # Папка с файлами ключей


# -----------------------------------------
#  Асинхронный USD -> RUB конвертер с кешем
# -----------------------------------------
_USD_RUB_CACHE = {"rate": None, "ts": 0}
_USD_RUB_CACHE_TTL = 60 * 10  # 10 минут
_FALLBACK_RATE = 100  # запасной курс, если всё упало


async def fetch_usd_rub_rate() -> Optional[float]:
    """Запрос курса USD->RUB с exchangerate.host (асинхронно)."""
    url = "https://api.exchangerate.host/latest?base=USD&symbols=RUB"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=10) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()
                rate = data.get("rates", {}).get("RUB")
                if rate:
                    return float(rate)
    except Exception:
        return None
    return None


async def usd_to_rub_async(usd: float) -> int:
    """
    Возвращает рублёвую стоимость (int) для переданного USD.
    Кеширует курс на _USD_RUB_CACHE_TTL секунд.
    """
    now = time.time()
    # использовать кеш, если свежий
    if _USD_RUB_CACHE["rate"] is not None and (now - _USD_RUB_CACHE["ts"] < _USD_RUB_CACHE_TTL):
        return int(usd * _USD_RUB_CACHE["rate"])

    # пробуем получить новый курс
    rate = await fetch_usd_rub_rate()
    if rate:
        _USD_RUB_CACHE["rate"] = rate
        _USD_RUB_CACHE["ts"] = now
        return int(usd * rate)

    # fallback на последний кеш
    if _USD_RUB_CACHE["rate"] is not None:
        return int(usd * _USD_RUB_CACHE["rate"])

    # если совсем ничего — запасной курс
    return int(usd * _FALLBACK_RATE)


# ===============================
# FSM
# ===============================
class CardTopUpState(StatesGroup):
    waiting_amount_rub = State()

class TopUpState(StatesGroup):
    waiting_amount = State()

class BuyState(StatesGroup):
    waiting_quantity = State()


# ===============================
# ТОВАРЫ + ФАЙЛЫ
# ===============================
CATEGORIES = {
    "🔥 Гретые аккаунты": ["G20", "G30", "G50", "G75", "G100", "G150"],
    "Не гретые аккаунты": ["N20", "N30", "N50", "N75"]
}

PRODUCTS = {
    "G20":  {"title": "🛍 20.000₽ $PLIT", "price": 39,  "file": "GRET20K.txt"},
    "G30":  {"title": "🛍 30.000₽ $PLIT", "price": 45,  "file": "GRET30K.txt"},
    "G50":  {"title": "🛍 50.000₽ $PLIT", "price": 65,  "file": "GRET50K.txt"},
    "G75":  {"title": "🛍 75.000₽ $PLIT", "price": 91,  "file": "GRET75K.txt"},
    "G100": {"title": "🛍 100.000₽ $PLIT", "price": 104, "file": "GRET100K.txt"},
    "G150": {"title": "🛍 150.000₽ $PLIT", "price": 130, "file": "GRET150K.txt"},

    "N20":  {"title": "🛍 20.000₽ $PLIT", "price": 26, "file": "NEEEEEEGRET20K.txt"},
    "N30":  {"title": "🛍 30.000₽ $PLIT", "price": 39, "file": "NEEEEEEGRET30K.txt"},
    "N50":  {"title": "🛍 50.000₽ $PLIT", "price": 52, "file": "NEEEEEEGRET50K.txt"},
    "N75":  {"title": "🛍 75.000₽ $PLIT", "price": 78, "file": "NEEEEEEGRET75K.txt"},
}


# ===============================
# Работа с остатками
# ===============================
def get_stock(product_code: str) -> int:
    file = PRODUCTS[product_code]["file"]
    path = os.path.join(BASE_PATH, file)

    if not os.path.isfile(path):
        return 0

    with open(path, "r", encoding="utf-8") as f:
        keys = [x.strip() for x in f if x.strip()]

    return len(keys)

def get_keys(product_code: str):
    file = PRODUCTS[product_code]["file"]
    path = os.path.join(BASE_PATH, file)

    if not os.path.isfile(path):
        return []

    with open(path, "r", encoding="utf-8") as f:
        return [x.strip() for x in f if x.strip()]

def mark_keys_sold(keys_to_remove: list, product_code: str):
    file = PRODUCTS[product_code]["file"]
    path = os.path.join(BASE_PATH, file)

    if not os.path.isfile(path):
        return

    with open(path, "r", encoding="utf-8") as f:
        keys = [x.strip() for x in f if x.strip()]

    remaining = [k for k in keys if k not in keys_to_remove]

    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(remaining))

# ===============================
# КЛАВИАТУРЫ
# ===============================

def main_menu_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👤 Профиль", callback_data="profile")],
        [InlineKeyboardButton(text="🛒 Категории", callback_data="categories")],
    ])

def profile_kb(show_topup=True):
    rows = []
    if show_topup:
        rows.append([InlineKeyboardButton(text="Пополнить баланс", callback_data="topup")])
    rows.append([InlineKeyboardButton(text="⬅ Вернуться", callback_data="back_to_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def categories_kb():
    rows = [[InlineKeyboardButton(text=cat, callback_data=f"cat|{cat}")] for cat in CATEGORIES]
    rows.append([InlineKeyboardButton(text="⬅ Вернуться", callback_data="back_to_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def products_kb_for_category(cat: str):
    rows = []
    for code in CATEGORIES[cat]:
        rows.append([InlineKeyboardButton(text=PRODUCTS[code]["title"], callback_data=f"prod|{code}")])
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data="categories")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def product_detail_kb(code: str):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Купить", callback_data=f"buy|{code}")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="back_to_category")],
    ])

# ===============================
# CryptoBot — создание инвойсов
# ===============================
async def create_invoice(amount: float, user_id: int):
    try:
        resp = await cryptobot_api.create_invoice_usdt(amount, user_id)
    except TypeError:
        resp = await cryptobot_api.create_invoice_usdt(amount)

    if not resp:
        return None, None

    if isinstance(resp, tuple):
        return resp[0], resp[1]

    if isinstance(resp, dict) and resp.get("ok"):
        r = resp["result"]
        return r.get("pay_url"), r.get("invoice_id")

    return None, None


async def check_invoice_paid(invoice_id: int):
    try:
        status = await cryptobot_api.get_invoice_status(invoice_id)
    except:
        return False

    return status in ("paid", "success", "confirming", "complete")


# ===============================
# /start
# ===============================
@dp.message(F.text == "/start")
async def start(message: Message):
    init_db()
    get_user(message.from_user.id)
    await message.answer("Добро пожаловать в DAFF SHOP! Используйте кнопки для навигации. 👇", reply_markup=main_menu_kb())


# ===============================
# ПРОФИЛЬ (с рублями)
# ===============================
@dp.callback_query(F.data == "profile")
async def cb_profile(callback: CallbackQuery):
    uid = callback.from_user.id
    _, balance, _ = get_user(uid)

    # асинхронно получаем рубли
    try:
        price_rub = usd_to_rub(balance)
    except Exception:
        price_rub = int(balance * 100)

    await callback.message.edit_text(
        f"👤 Профиль\n"
        f"ID: {uid}\n"
        f"Баланс: <b>{balance} USD</b> "
        f"(<b>{price_rub} RUB</b>)",
        reply_markup=profile_kb()
    )

@dp.message(F.text.startswith("/setrub"))
async def cmd_setrub(message: Message):
    if message.from_user.id != ADMIN_ID:
        return await message.answer("❌ У вас нет прав.")

    try:
        rate = float(message.text.split()[1])
    except:
        return await message.answer("Использование: <b>/setrub 84</b>")

    set_rub_rate(rate)
    await message.answer(f"Курс установлен: <b>1 USD = {rate} RUB</b>")

@dp.message(F.text.startswith("/addbalance"))
async def cmd_addbalance(message: Message):
    # Проверка админа
    if message.from_user.id != ADMIN_ID:
        return await message.answer("❌ У вас нет прав.")

    parts = message.text.split()

    if len(parts) != 3:
        return await message.answer("Использование:\n<b>/addbalance USER_ID AMOUNT</b>")

    try:
        user_id = int(parts[1])
        amount = float(parts[2])
    except:
        return await message.answer("Ошибка: user_id или сумма указаны неверно.")

    # Проверка, существует ли пользователь
    user = get_user(user_id)
    if user is None:
        return await message.answer("❌ Пользователь не найден в базе.")

    # Пополнение баланса
    update_balance(user_id, amount)

    await message.answer(
        f"Баланс пользователя <b>{user_id}</b> пополнен на <b>{amount} USDT</b>."
    )

    try:
        await bot.send_message(
            user_id, 
            f"💳 Ваш баланс был пополнен администратором на <b>{amount} USDT</b>."
        )
    except:
        pass

@dp.callback_query(F.data == "topup")
async def cb_topup(callback: CallbackQuery):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💳 CryptoBot (USDT)", callback_data="topup_crypto")],
        [InlineKeyboardButton(text="💵 Карта (RUB)", callback_data="topup_card")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="profile")]
    ])
    await callback.message.edit_text("Выберите способ пополнения:", reply_markup=kb)

@dp.callback_query(F.data == "topup_card")
async def cb_topup_card(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_text("Введите сумму пополнения в RUB:")
    await state.set_state(CardTopUpState.waiting_amount_rub)

@dp.callback_query(F.data == "topup_crypto")
async def cb_topup_crypto(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_text("Введите сумму пополнения в USDT:")
    await state.set_state(TopUpState.waiting_amount)

@dp.message(CardTopUpState.waiting_amount_rub)
async def process_card_topup(message: Message, state: FSMContext):
    try:
        amount_rub = int(message.text)
        if amount_rub <= 0:
            raise ValueError
    except:
        return await message.answer("Введите корректное число (например: 500).")

    await state.clear()

    # тут просто показываем реквизиты и инструкцию, платёж проверяется вручную админом
    await message.answer(
        "Реквизиты для оплаты:\n"
        "<code>2200 2418 0356 5005</code>\n\n"
        f"Сумма: {amount_rub} RUB\n\n"
        "После перевода нажмите /paid"
    )

    await callback.message.edit_text("Выберите способ пополнения:", reply_markup=kb)

@dp.message(TopUpState.waiting_amount)
async def process_topup_amount(message: Message, state: FSMContext):
    try:
        amount = float(message.text)
        if amount <= 0:
            raise ValueError
    except:
        return await message.answer("Введите корректное число.")

    user_id = message.from_user.id
    pay_url, invoice_id = await create_invoice(amount, user_id)
    await state.clear()

    if not pay_url:
        return await message.answer("Ошибка при создании инвойса.")

    # создаём список ожидающих инвойсов
    if not hasattr(bot, "pending_invoices"):
        bot.pending_invoices = {}

    bot.pending_invoices[invoice_id] = (user_id, amount)

    await message.answer(f"💳 Оплатите по ссылке:\n{pay_url}")
    await message.answer("После оплаты нажмите /paid")

@dp.message(F.text == "/paid")
async def cmd_paid(message: Message):
    uid = message.from_user.id

    # Проверяем криптобот-операции (оставляем как есть)
    pending = getattr(bot, "pending_invoices", {})
    for invoice_id, (user, amount) in pending.items():
        if user == uid:
            paid = await check_invoice_paid(invoice_id)
            if paid:
                update_balance(uid, amount)
                bot.pending_invoices.pop(invoice_id, None)

                # уведомление админу
                try:
                    await bot.send_message(
                        ADMIN_ID,
                        f"✅ Пользователь <b>{uid}</b> оплатил крипто-инвойс.\n"
                        f"Сумма: <b>{amount} USDT</b>"
                    )
                except:
                    pass

                return await message.answer(f"💳 Пополнение успешно! Баланс +{amount} USDT")

    # Если криптобот ничего не нашёл → карта или фейл
    await message.answer(
        "❌ Платеж не найден.\n"
        "Подождите пару минут или обратитесь в поддержку: @aoasex"
    )

    # Уведомление админу, что пользователь нажал /paid
    try:
        await bot.send_message(
            ADMIN_ID,
            f"⚠️ Мамонт <b>{uid}</b> нажал /paid.\n"
            f"Юзерка: @{message.from_user.username}\n"
            "Мамонт на крючке\n"
            "Проверь балик дропа"
        )
    except:
        pass

# ===============================
# Категории
# ===============================
@dp.callback_query(F.data == "categories")
async def cb_categories_menu(callback: CallbackQuery):
    await callback.message.edit_text("Выберите категорию:", reply_markup=categories_kb())


@dp.callback_query(F.data.startswith("cat|"))
async def cb_category(callback: CallbackQuery):
    cat_name = callback.data.split("|")[1]
    await callback.message.edit_text(
        f"Категория: <b>{cat_name}</b>",
        reply_markup=products_kb_for_category(cat_name)
    )


# ===============================
# ТОВАР
# ===============================
@dp.callback_query(F.data.startswith("prod|"))
async def cb_product(callback: CallbackQuery):
    code = callback.data.split("|")[1]
    prod = PRODUCTS[code]

    stock = get_stock(code)
    price_usd = prod["price"]

    # асинхронно получаем рубли
    try:
        price_rub = usd_to_rub(price_usd)
    except Exception:
        price_rub = int(price_usd * 100)

    text = (
        f"{prod['title']}\n"
        f"💵 Цена за 1 в USD: <b>{price_usd}$</b>\n"
        f"🇷🇺 Цена за 1 в RUB: <b>{price_rub}₽</b>\n"
        f"📦 Доступно аккаунтов: <b>{stock}</b>"
    )

    await callback.message.edit_text(text, reply_markup=product_detail_kb(code))


# ===============================
# Покупка
# ===============================
@dp.callback_query(F.data.startswith("buy|"))
async def cb_buy(callback: CallbackQuery, state: FSMContext):
    await state.set_state(BuyState.waiting_quantity)
    await state.update_data(product_code=callback.data.split("|")[1])
    await callback.message.answer("Введите количество:")


@dp.message(BuyState.waiting_quantity)
async def process_buy(message: Message, state: FSMContext):
    try:
        qty = int(message.text)
        if qty <= 0:
            raise ValueError
    except:
        await message.answer("Введите число.")
        return

    data = await state.get_data()
    code = data["product_code"]

    price = PRODUCTS[code]["price"]
    total = qty * price

    uid = message.from_user.id
    _, balance, _ = get_user(uid)

    # Проверка баланса
    if balance < total:
        await message.answer(f"Недостаточно средств. Нужно {total}$, у вас {balance}$.")
        await state.clear()
        return

    # Получаем ключи
    keys = get_keys(code)

    # >> ЕСЛИ НЕ ХВАТАЕТ АККАУНТОВ <<
    if len(keys) < qty:
        await message.answer(
            f"Доступно аккаунтов: <b>{qty}</b>\n"
            f"Напишите в поддержку @aoasex или ожидайте пополнения."
        )
        await state.clear()
        return

    # >> ВСЕГДА вместо покупки <<
    await message.answer(
        f"Доступно аккаунтов: <b>{qty}</b>\n"
        f"Напишите в поддержку для выдачи товара @aoasex."
    )

    await state.clear()
    return

# ===============================
# Навигация
# ===============================
@dp.callback_query(F.data == "back_to_menu")
async def cb_back(callback: CallbackQuery):
    await callback.message.edit_text("Главное меню:", reply_markup=main_menu_kb())


@dp.callback_query(F.data == "back_to_category")
async def cb_back_cat(callback: CallbackQuery):
    await callback.message.edit_text("Выберите категорию:", reply_markup=categories_kb())


# ===============================
# Запуск
# ===============================
async def main():
    init_db()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())