import os
import re  # Для очистки имен папок от спецсимволов
from datetime import datetime
from aiogram import Router, types, F, Bot
from aiogram.filters import CommandStart
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

# Импорт всех необходимых функций из services.py
from services import (
    check_and_add_user,
    update_user_phone,
    update_user_callsign,
    get_user_info,
    mark_user_paid,
    get_future_events,
    get_future_trainings
)

router = Router()

# Словарь для перевода номера месяца в название на русском
RUS_MONTHS = {
    1: "Январь", 2: "Февраль", 3: "Март", 4: "Апрель",
    5: "Май", 6: "Июнь", 7: "Июль", 8: "Август",
    9: "Сентябрь", 10: "Октябрь", 11: "Ноябрь", 12: "Декабрь"
}


# Определение состояний (Машина состояний)
class RegState(StatesGroup):
    waiting_for_callsign = State()  # Ждем ввод позывного
    waiting_for_payment_proof = State()  # Ждем PDF с чеком


# --- КЛАВИАТУРА ---
def get_main_kb():
    return ReplyKeyboardMarkup(
        keyboard=[
            # Кнопки Мероприятий и Тренировок в один ряд
            [KeyboardButton(text="📅 Мероприятия"), KeyboardButton(text="🏋️ Тренировки")],
            [KeyboardButton(text="📱 Отправить номер", request_contact=True)],
            [KeyboardButton(text="🪖 Ввести позывной")],
            [KeyboardButton(text="💰 Оплачены ли взносы?"), KeyboardButton(text="💳 Я оплатил взносы")]
        ],
        resize_keyboard=True
    )


# --- ВСПОМОГАТЕЛЬНАЯ ФУНКЦИЯ ---
def sanitize_filename(name):
    """
    Удаляет спецсимволы, чтобы имя папки не сломало путь.
    Например: "AC/DC" -> "ACDC"
    """
    return re.sub(r'[^\w\s-]', '', name).strip()


# --- ХЭНДЛЕРЫ ---

@router.message(CommandStart())
async def cmd_welcome(message: types.Message, state: FSMContext):
    await state.clear()  # Сбрасываем любые активные состояния
    user = message.from_user

    # Регистрируем пользователя в CSV, если его там нет
    check_and_add_user(
        user.id,
        f"@{user.username}" if user.username else "None",
        user.first_name,
        user.last_name if user.last_name else "None",
        "None", "None"
    )

    await message.answer(f"Привет, {user.first_name}! Меню перед тобой:", reply_markup=get_main_kb())


# --- 1. ОБРАБОТКА МЕРОПРИЯТИЙ ---
@router.message(F.text == "📅 Мероприятия")
async def show_events_handler(message: types.Message):
    events = get_future_events()

    if not events:
        await message.answer("На данный момент запланированных мероприятий нет.")
        return

    response_text = "<b>🗓 Ближайшие мероприятия:</b>\n\n"
    for date_str, desc in events:
        response_text += (
            f"📅 <b>Дата:</b> {date_str}\n"
            f"ℹ️ <b>Описание:</b> {desc}\n"
            f"{'-' * 20}\n"
        )

    await message.answer(response_text, parse_mode="HTML")


# --- 2. ОБРАБОТКА ТРЕНИРОВОК ---
@router.message(F.text == "🏋️ Тренировки")
async def show_trainings_handler(message: types.Message):
    trainings = get_future_trainings()

    if not trainings:
        await message.answer("На данный момент запланированных тренировок нет.")
        return

    response_text = "<b>🏋️ Ближайшие тренировки:</b>\n\n"
    for date_str, desc in trainings:
        response_text += (
            f"📆 <b>Дата:</b> {date_str}\n"
            f"ℹ️ <b>Описание:</b> {desc}\n"
            f"{'-' * 20}\n"
        )

    await message.answer(response_text, parse_mode="HTML")


# --- 3. ОБРАБОТКА КОНТАКТА ---
@router.message(F.contact)
async def handle_contact(message: types.Message):
    # Проверка, что юзер отправил свой контакт, а не чужой
    if message.contact.user_id != message.from_user.id:
        await message.answer("Это не твой контакт!")
        return
    update_user_phone(message.from_user.id, message.contact.phone_number)
    await message.answer("✅ Номер сохранен!", reply_markup=get_main_kb())


# --- 4. ОБРАБОТКА ПОЗЫВНОГО ---
@router.message(F.text == "🪖 Ввести позывной")
async def start_callsign_input(message: types.Message, state: FSMContext):
    await state.set_state(RegState.waiting_for_callsign)
    await message.answer("Напиши свой позывной:", reply_markup=types.ReplyKeyboardRemove())


@router.message(RegState.waiting_for_callsign)
async def process_callsign(message: types.Message, state: FSMContext):
    update_user_callsign(message.from_user.id, message.text)
    await state.clear()
    await message.answer(f"✅ Позывной «{message.text}» принят!", reply_markup=get_main_kb())


# --- 5. ПРОВЕРКА ОПЛАТЫ ---
@router.message(F.text == "💰 Оплачены ли взносы?")
async def check_payment_status(message: types.Message):
    user_id = message.from_user.id
    info = get_user_info(user_id)

    if not info:
        await message.answer("Ошибка: вас нет в базе. Нажмите /start")
        return

    callsign = info['callsign']
    is_paid = info['is_paid']
    paid_date = info['paid_until']

    # Если позывного нет, обращаемся по имени
    name_to_use = callsign if callsign != "None" else message.from_user.first_name

    if is_paid == "Да":
        await message.answer(f"{name_to_use}, у Вас ОПЛАЧЕН взнос в этом месяце. (Дата: {paid_date}) ✅")
    else:
        await message.answer(f"{name_to_use}, взносы НЕ оплачены. ❌")


# --- 6. ЗАГРУЗКА ЧЕКА (ОПЛАТА) ---
@router.message(F.text == "💳 Я оплатил взносы")
async def start_payment_proof(message: types.Message, state: FSMContext):
    await state.set_state(RegState.waiting_for_payment_proof)
    await message.answer(
        "Пожалуйста, отправь файл **PDF** с подтверждением оплаты.",
        reply_markup=types.ReplyKeyboardRemove(),
        parse_mode="Markdown"
    )


@router.message(RegState.waiting_for_payment_proof, F.document)
async def process_payment_document(message: types.Message, state: FSMContext, bot: Bot):
    document = message.document
    user_id = message.from_user.id

    # Проверка формата
    if document.mime_type != "application/pdf":
        await message.answer("⚠️ Это не PDF. Пожалуйста, отправь именно PDF файл.")
        return

    # Получаем данные пользователя для имени папки
    info = get_user_info(user_id)

    # Определяем имя папки (Позывной или ID)
    if info and info['callsign'] != "None":
        user_folder_name = sanitize_filename(info['callsign'])
    else:
        user_folder_name = f"User_{user_id}"

    # Если после очистки имя пустое (редкий случай), берем ID
    if not user_folder_name:
        user_folder_name = f"User_{user_id}"

    # Определяем текущий Год и Месяц
    now = datetime.now()
    year_str = str(now.year)
    month_str = RUS_MONTHS[now.month]

    # Формируем полный путь: receipts / Позывной / 2024 / Май
    full_folder_path = os.path.join("receipts", user_folder_name, year_str, month_str)

    # Создаем папки (если их нет)
    os.makedirs(full_folder_path, exist_ok=True)

    # Имя файла: check_число-часы-минуты.pdf
    file_name = f"check_{now.strftime('%d-%H-%M')}.pdf"
    destination = os.path.join(full_folder_path, file_name)

    # Скачиваем файл с серверов Telegram
    file_info = await bot.get_file(document.file_id)
    await bot.download_file(file_info.file_path, destination)

    # Обновляем статус оплаты в базе
    mark_user_paid(user_id, now.strftime("%Y-%m-%d"))

    await state.clear()
    await message.answer(
        f"✅ Чек принят!\nСохранен в папку: `{user_folder_name}/{year_str}/{month_str}`",
        reply_markup=get_main_kb(),
        parse_mode="Markdown"
    )


# Если пользователь прислал текст вместо файла в режиме загрузки чека
@router.message(RegState.waiting_for_payment_proof)
async def warning_payment_proof(message: types.Message):
    await message.answer("Я жду файл PDF. Отправь чек или нажми /start для отмены.")