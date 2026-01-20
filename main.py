import asyncio
import logging
import os
import calendar
from datetime import datetime

from dotenv import load_dotenv
from aiogram import Bot, Dispatcher
from apscheduler.schedulers.asyncio import AsyncIOScheduler

# Импорт модулей
from handlers import Welcome
from services import get_all_user_ids, reset_all_payments

# Загрузка переменных
load_dotenv()
logging.basicConfig(level=logging.INFO)

# Получаем настройки из .env (с запасными значениями по умолчанию)
# int() нужен, так как из .env всё приходит как строка текста
DAYS_BEFORE = int(os.getenv("REMINDER_DAYS_BEFORE", 3))
RUN_HOUR = int(os.getenv("SCHEDULER_HOUR", 10))
RUN_MINUTE = int(os.getenv("SCHEDULER_MINUTE", 0))


async def check_and_notify_payment(bot: Bot):
    """
    Функция проверки даты.
    Берет количество дней отступа из переменной DAYS_BEFORE.
    """
    now = datetime.now()

    # Сколько дней в текущем месяце
    days_in_month = calendar.monthrange(now.year, now.month)[1]

    # Вычисляем день срабатывания
    target_day = days_in_month - DAYS_BEFORE

    # Логирование для отладки (чтобы видеть в консоли, что проверка идет)
    logging.info(f"[Scheduler] Проверка даты. Сегодня: {now.day}. Цель: {target_day} (за {DAYS_BEFORE} дн. до конца)")

    if now.day != target_day:
        return

    # --- ДЕНЬ Х НАСТУПИЛ ---
    logging.info("!!! НАСТУПИЛ ДЕНЬ ОПЛАТЫ !!!")

    reset_all_payments()
    user_ids = get_all_user_ids()

    count = 0
    for user_id in user_ids:
        try:
            await bot.send_message(
                chat_id=user_id,
                text=(
                    "⚠️ **Напоминание о взносах!**\n\n"
                    f"До конца месяца осталось {DAYS_BEFORE} дня(ей).\n"
                    "Ваш статус оплаты сброшен на «Не оплачено».\n"
                    "Пожалуйста, произведите оплату и отправьте чек боту."
                ),
                parse_mode="Markdown"
            )
            count += 1
            await asyncio.sleep(0.1)
        except Exception as e:
            logging.error(f"Не удалось отправить {user_id}: {e}")

    logging.info(f"Рассылка завершена. Уведомлено: {count}")


async def main():
    token = os.getenv("BOT_TOKEN")
    if not token:
        print("Ошибка: Токен не найден")
        return

    bot = Bot(token=token)
    dp = Dispatcher()
    dp.include_router(Welcome.router)

    # Инициализация планировщика
    scheduler = AsyncIOScheduler(timezone='Asia/Vladivostok')

    # Используем переменные времени из .env
    scheduler.add_job(
        check_and_notify_payment,
        trigger='cron',
        hour=RUN_HOUR,
        minute=RUN_MINUTE,
        kwargs={'bot': bot}
    )

    scheduler.start()

    print(f"Бот запущен! Планировщик сработает в {RUN_HOUR}:{RUN_MINUTE:02d}")
    print(f"День срабатывания: за {DAYS_BEFORE} дня до конца месяца.")

    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Бот остановлен")