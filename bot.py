import asyncio
import logging
from aiogram import Bot, Dispatcher, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import Message, CallbackQuery, ContentType
from aiogram import F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.utils.keyboard import InlineKeyboardBuilder

from config import BOT_TOKEN, CHANNEL_USERNAME, OWNER_ID, ADMIN_IDS
import database as db
from aiogram.fsm.state import State

logging.basicConfig(level=logging.INFO)

# Инициализация
storage = MemoryStorage()
dp = Dispatcher(storage=storage)
router = Router()
dp.include_router(router)

db.init_db()

# Старт команды
@router.message(CommandStart())
async def start(message: Message):
    await message.answer("Привет! Отправьте фото, видео или GIF для предложения поста.")

# Обработка заявок
@router.message(F.content_type.in_({ContentType.PHOTO, ContentType.VIDEO, ContentType.ANIMATION}))
async def handle_submission(message: Message, state: FSMContext):
    ct = message.content_type
    if ct == ContentType.PHOTO:
        fid = message.photo[-1].file_id
    elif ct == ContentType.VIDEO:
        if message.video is None:
            await message.answer("Ошибка: видео не найдено.")
            return
        fid = message.video.file_id
    elif ct == ContentType.ANIMATION:
        if message.animation is None:
            await message.answer("Ошибка: анимация не найдена.")
            return
        fid = message.animation.file_id
    else:
        await message.answer("Ошибка: неподдерживаемый тип контента.")
        return

    caption = message.caption or ""
    sub_id = db.add_submission(message.from_user.id, message.from_user.username or str(message.from_user.id), ct,
                               fid, caption)
    await message.answer(f"Ваша заявка #{sub_id} принята!")

    # Отправляем заявку владельцу и выбранным администраторам
    await Bot(BOT_TOKEN).send_message(OWNER_ID,
                                      f"Заявка #{sub_id} от @{message.from_user.username or message.from_user.id}. Используйте /review_{sub_id}")

    # Отправляем заявку всем администраторам
    for admin_id in ADMIN_IDS:
        try:
            await Bot(BOT_TOKEN).send_message(admin_id,
                                              f"Заявка #{sub_id} от @{message.from_user.username or message.from_user.id}. Используйте /review_{sub_id}")
        except Exception as e:
            logging.error(f"Ошибка при отправке заявки администратору {admin_id}: {e}")

# Обработчик просмотра заявки
@router.message(lambda message: message.text and message.text.startswith("/review_"))
async def review_handler(message: Message):
    sub_id = int(message.text.split("_")[1])
    sub = db.get_submission(sub_id)
    if not sub:
        await message.answer("Заявка не найдена.")
        return

    # Отправка медиа
    if sub[3] == ContentType.PHOTO:
        await message.answer_photo(sub[4], caption=sub[5])
    elif sub[3] == ContentType.VIDEO:
        await message.answer_video(sub[4], caption=sub[5])
    else:
        await message.answer_animation(sub[4], caption=sub[5])

    kb = InlineKeyboardBuilder()
    kb.button(text="Одобрить", callback_data=f"approve:{sub_id}")
    kb.button(text="Отклонить", callback_data=f"reject:{sub_id}")
    kb.adjust(2)

    await message.answer("Выберите действие:", reply_markup=kb.as_markup())

# Обработка одобрения заявки
@router.callback_query(lambda c: c.data and c.data.startswith("approve:"))
async def approve_submission(query: CallbackQuery, state: FSMContext):
    sub_id = int(query.data.split(":")[1])
    sub = db.get_submission(sub_id)

    if not sub:
        await query.answer("Заявка не найдена.")
        return

    # Обрабатываем одобрение заявки
    db.update_submission_status(sub_id, "approved")

    # Текст, который должен добавляться в конец поста
    additional_text = "\n\nЧат для общения/знакомств l Предложка (@videofotopublic)"

    # Отправка медиа в канал
    try:
        if sub[3] == ContentType.PHOTO:
            # Если фото
            await query.bot.send_photo(CHANNEL_USERNAME, sub[4], caption=sub[5] + additional_text)
        elif sub[3] == ContentType.VIDEO:
            # Если видео
            await query.bot.send_video(CHANNEL_USERNAME, sub[4], caption=sub[5] + additional_text)
        elif sub[3] == ContentType.ANIMATION:
            # Если анимация
            await query.bot.send_animation(CHANNEL_USERNAME, sub[4], caption=sub[5] + additional_text)
    except Exception as e:
        logging.error(f"Ошибка при отправке сообщения в канал: {e}")

    # Уведомление автору заявки
    try:
        await query.bot.send_message(sub[1], f"Ваша заявка #{sub_id} одобрена.\n\n{sub[5]}")
    except Exception as e:
        logging.error(f"Ошибка при отправке сообщения автору заявки: {e}")

    # Уведомление всем администраторам
    for admin_id in ADMIN_IDS:
        try:
            await query.bot.send_message(admin_id, f"Заявка #{sub_id} была одобрена и больше не доступна для администраторов.")
        except Exception as e:
            logging.error(f"Ошибка при отправке сообщения администратору {admin_id}: {e}")

    # Удаляем заявку у администраторов
    await query.message.delete()
    await query.answer("Заявка одобрена.")

# Обработка отклонения заявки с возможностью указать причину
@router.callback_query(lambda c: c.data and c.data.startswith("reject:"))
async def reject_submission(query: CallbackQuery, state: FSMContext):
    sub_id = int(query.data.split(":")[1])
    sub = db.get_submission(sub_id)

    if not sub:
        await query.answer("Заявка не найдена.")
        return

    # Переход в состояние для ввода причины отклонения
    await state.update_data(target_id=sub_id)
    await state.set_state(State("waiting_for_rejection_reason"))
    await query.message.answer("Введите причину отклонения заявки:")

# Обработка причины отклонения
@router.message(State("waiting_for_rejection_reason"))
async def process_rejection_reason(message: Message, state: FSMContext):
    data = await state.get_data()
    sub_id = data.get("target_id")
    rejection_reason = message.text

    if not rejection_reason:
        await message.answer("Причина отклонения не может быть пустой.")
        return

    # Логика для обновления статуса отклонения и причины
    db.update_submission_status(sub_id, "rejected", rejection_reason)

    # Отправка сообщения автору заявки
    sub = db.get_submission(sub_id)
    try:
        await message.bot.send_message(sub[1], f"Ваша заявка #{sub_id} отклонена.\nПричина: {rejection_reason}")
    except Exception as e:
        logging.error(f"Ошибка при отправке сообщения автору заявки: {e}")

    # Уведомление всем администраторам
    for admin_id in ADMIN_IDS:
        try:
            await message.bot.send_message(admin_id, f"Заявка #{sub_id} была отклонена и больше не доступна для администраторов.")
        except Exception as e:
            logging.error(f"Ошибка при отправке сообщения администратору {admin_id}: {e}")

    # Удаляем заявку у администраторов
    await message.delete()
    await state.clear()
    await message.answer(f"Заявка #{sub_id} отклонена. Причина: {rejection_reason}")

# Статистика
@router.message(Command(commands=["stats"]))
async def stats_handler(message: Message):
    cnt = db.count_checked_by_manager(message.from_user.id)
    await message.answer(f"Вы обработали {cnt} заявок.")

# Главная функция
async def main():
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
