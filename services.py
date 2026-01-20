import csv
import os
from datetime import datetime

FILE_NAME = 'members.csv'
EVENTS_FILE = 'events.csv'
TRAININGS_FILE = 'trainings.csv'

# Заголовки (0-id, 1-user, 2-first, 3-last, 4-phone, 5-callsign, 6-is_paid, 7-paid_until)
HEADERS = [
    'id', 'username', 'first_name', 'last_name',
    'phone', 'callsign', 'is_paid', 'paid_until'
]


def force_write(file_object):
    file_object.flush()
    os.fsync(file_object.fileno())


def check_and_add_user(user_id, username, first_name, last_name, phone, callsign):
    if not os.path.exists(FILE_NAME):
        with open(FILE_NAME, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(HEADERS)
            force_write(f)

    existing_ids = []
    with open(FILE_NAME, 'r', newline='', encoding='utf-8') as f:
        reader = csv.reader(f)
        try:
            next(reader)
        except StopIteration:
            pass
        for row in reader:
            if row:
                existing_ids.append(str(row[0]))

    if str(user_id) not in existing_ids:
        with open(FILE_NAME, 'a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow([
                user_id, username, first_name, last_name,
                phone, callsign, "Нет", "None"
            ])
            force_write(f)
        return True
    return False


def update_user_phone(user_id, new_phone):
    return _update_field(user_id, 4, new_phone)


def update_user_callsign(user_id, new_callsign):
    return _update_field(user_id, 5, new_callsign)


# --- НОВАЯ ФУНКЦИЯ: ОТМЕТИТЬ ОПЛАТУ ---
def mark_user_paid(user_id, payment_date):
    """
    Ставит is_paid = 'Да' (индекс 6) и дату (индекс 7)
    """
    success1 = _update_field(user_id, 6, "Да")
    success2 = _update_field(user_id, 7, payment_date)
    return success1 and success2


# --- НОВАЯ ФУНКЦИЯ: ПОЛУЧИТЬ ДАННЫЕ ЮЗЕРА ---
def get_user_info(user_id):
    """
    Возвращает словарь с данными пользователя или None
    """
    if not os.path.exists(FILE_NAME):
        return None

    with open(FILE_NAME, 'r', newline='', encoding='utf-8') as f:
        reader = csv.reader(f)
        try:
            next(reader)
        except StopIteration:
            pass
        for row in reader:
            if len(row) > 0 and str(row[0]) == str(user_id):
                return {
                    'callsign': row[5],
                    'is_paid': row[6],
                    'paid_until': row[7]
                }
    return None


# Вспомогательная универсальная функция обновления поля
def _update_field(user_id, col_index, value):
    if not os.path.exists(FILE_NAME):
        return False

    rows = []
    with open(FILE_NAME, 'r', newline='', encoding='utf-8') as f:
        reader = csv.reader(f)
        rows = list(reader)

    updated = False
    for row in rows:
        if len(row) > 0 and str(row[0]) == str(user_id):
            row[col_index] = value
            updated = True
            break

    if updated:
        with open(FILE_NAME, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerows(rows)
            force_write(f)
    return updated


# ... (весь предыдущий код)

def get_all_user_ids():
    """Возвращает список ID всех пользователей из CSV"""
    if not os.path.exists(FILE_NAME):
        return []

    ids = []
    with open(FILE_NAME, 'r', newline='', encoding='utf-8') as f:
        reader = csv.reader(f)
        try:
            next(reader)  # Пропускаем заголовки
        except StopIteration:
            pass
        for row in reader:
            if row:
                ids.append(int(row[0]))  # ID у нас в первой колонке
    return ids


def reset_all_payments():
    """
    Проходится по всем пользователям и ставит:
    is_paid = 'Нет'
    paid_until = 'None'
    """
    if not os.path.exists(FILE_NAME):
        return

    rows = []
    with open(FILE_NAME, 'r', newline='', encoding='utf-8') as f:
        reader = csv.reader(f)
        rows = list(reader)

    # Заголовки (индекс 0) не трогаем, начинаем с 1
    # Индексы колонок: 6 - is_paid, 7 - paid_until
    for i in range(1, len(rows)):
        if len(rows[i]) > 7:  # Проверка, чтобы не сломать битые строки
            rows[i][6] = "Нет"
            rows[i][7] = "None"

    with open(FILE_NAME, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerows(rows)
        force_write(f)


def get_future_events():
    """
    Читает CSV, парсит даты и возвращает список только будущих мероприятий.
    Возвращает список кортежей: [('25.01.2026', 'Описание...'), ...]
    """
    if not os.path.exists(EVENTS_FILE):
        return []

    future_events = []
    # Получаем сегодняшнюю дату (без времени), чтобы сравнивать
    today = datetime.now().date()

    with open(EVENTS_FILE, 'r', newline='', encoding='utf-8') as f:
        reader = csv.reader(f)
        for row in reader:
            # Пропускаем пустые строки или строки, где меньше 2 столбцов
            if not row or len(row) < 2:
                continue

            date_str = row[0].strip()
            description = row[1].strip()

            try:
                # Превращаем строку "25.01.2026" в объект даты
                event_date = datetime.strptime(date_str, "%d.%m.%Y").date()

                # Сравниваем: если дата мероприятия больше или равна сегодня
                if event_date >= today:
                    future_events.append((date_str, description))
            except ValueError:
                # Если дата написана криво (например "завтра"), пропускаем эту строку
                continue

    return future_events


def _read_future_items_from_csv(filename):
    """
    Универсальная внутренняя функция.
    Читает любой файл (events или trainings) и возвращает будущие даты.
    """
    if not os.path.exists(filename):
        return []

    future_items = []
    today = datetime.now().date()

    with open(filename, 'r', newline='', encoding='utf-8') as f:
        reader = csv.reader(f)
        for row in reader:
            if not row or len(row) < 2:
                continue

            date_str = row[0].strip()
            description = row[1].strip()

            try:
                item_date = datetime.strptime(date_str, "%d.%m.%Y").date()
                if item_date >= today:
                    future_items.append((date_str, description))
            except ValueError:
                continue

    return future_items


# Функция для мероприятий (использует универсальную)
def get_future_events():
    return _read_future_items_from_csv(EVENTS_FILE)


# Функция для тренировок (использует универсальную)
def get_future_trainings():
    return _read_future_items_from_csv(TRAININGS_FILE)