import logging
import os
from datetime import datetime

from dotenv import load_dotenv
from notion_client import Client as NotionClient
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)
import google.generativeai as genai

load_dotenv()

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
NOTION_TOKEN = os.getenv("NOTION_TOKEN")
NOTION_DATABASE_ID = os.getenv("NOTION_DATABASE_ID")

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

genai.configure(api_key=GEMINI_API_KEY)
gemini = genai.GenerativeModel("gemini-1.5-flash")
notion = NotionClient(auth=NOTION_TOKEN)

# {user_id: "uz" | "ru"}
user_lang: dict[int, str] = {}


def build_prompt(topic: str, lang: str) -> str:
    if lang == "uz":
        return f"""Sen professional infografik dizayner uchun TZ (texnik topshiriq) yozuvchi mutaxassissan.

Quyidagi mavzu asosida infografik post uchun to'liq, aniq va professional TZ yarat.

📌 Mavzu: {topic}

Quyidagi barcha bo'limlarni to'ldir:

**1. SARLAVHA**
Infografikning sarlavhasi va tagline

**2. MAQSAD**
Bu infografik nima maqsadda yaratilmoqda

**3. MAQSADLI AUDITORIYA**
Kim uchun (yosh, qiziqishlar, ijtimoiy holat)

**4. ASOSIY XABAR**
Tomoshabin nima olib ketishi kerak (2-3 jumla)

**5. FORMAT VA O'LCHAMLAR**
- Post turi: Instagram post / Story / Telegram post
- O'lcham: masalan 1080×1080px yoki 1080×1920px
- Orientatsiya: gorizontal / vertikal / kvadrat

**6. VIZUAL USLUB**
- Umumiy stil: minimalist / bold / corporate / playful / elegant
- Kayfiyat: professional / iliq / dinamik / ishonchli
- Ilhom tavsiyasi

**7. RANG PALITRA**
- Asosiy rang: #XXXXXX
- Ikkinchi rang: #XXXXXX
- Fon rangi: #XXXXXX
- Matn rangi: #XXXXXX
- Accent rang: #XXXXXX

**8. TIPOGRAFIYA**
- Sarlavha shrifti: (nom, og'irlik, o'lcham)
- Asosiy matn shrifti: (nom, og'irlik, o'lcham)
- Raqamlar/statistika uchun shrift

**9. TARKIB BLOKLARI**
Har bir blokni batafsil tavsiflang (kamida 4-6 blok):
- [Blok 1 — Header]: ...
- [Blok 2 — ...]: ...

**10. MATNLAR**
- Sarlavha: "..."
- Kichik sarlavhalar: "..."
- Asosiy faktlar/statistikalar
- Izoh/footnote

**11. VIZUAL ELEMENTLAR**
- Ikonkalar: nima va qayerda
- Rasmlar/Ilustratsiyalar: tavsif
- Grafiklar/Diagrammalar: (agar kerak)
- Dekorativ elementlar

**12. CTA**
Harakatga chaqiriq matni (agar kerak)

**13. QO'SHIMCHA IZOHLAR**
Dizayner uchun muhim eslatmalar

Barcha matnlarni o'zbek tilida yaz. TZ professional va dizayner darhol ishlashni boshlashi mumkin bo'lgan darajada aniq bo'lsin."""
    else:
        return f"""Ты специалист по написанию ТЗ для профессиональных инфографических дизайнеров.

Создай полное, чёткое и профессиональное ТЗ для инфографического поста по теме:

📌 Тема: {topic}

Заполни все разделы:

**1. ЗАГОЛОВОК**
Название инфографики и tagline

**2. ЦЕЛЬ**
С какой целью создаётся эта инфографика

**3. ЦЕЛЕВАЯ АУДИТОРИЯ**
Для кого (возраст, интересы, социальный статус)

**4. ОСНОВНОЕ СООБЩЕНИЕ**
Что зритель должен вынести (2-3 предложения)

**5. ФОРМАТ И РАЗМЕРЫ**
- Тип поста: Instagram post / Story / Telegram post
- Размер: например 1080×1080px или 1080×1920px
- Ориентация: горизонтальная / вертикальная / квадрат

**6. ВИЗУАЛЬНЫЙ СТИЛЬ**
- Общий стиль: minimalist / bold / corporate / playful / elegant
- Настроение: профессиональный / тёплый / динамичный / доверительный
- Рекомендации для вдохновения

**7. ЦВЕТОВАЯ ПАЛИТРА**
- Основной цвет: #XXXXXX
- Вторичный цвет: #XXXXXX
- Цвет фона: #XXXXXX
- Цвет текста: #XXXXXX
- Акцентный цвет: #XXXXXX

**8. ТИПОГРАФИКА**
- Шрифт заголовка: (название, жирность, размер)
- Шрифт основного текста: (название, жирность, размер)
- Шрифт для цифр/статистики

**9. БЛОКИ СОДЕРЖАНИЯ**
Подробное описание каждого блока (минимум 4-6 блоков):
- [Блок 1 — Header]: ...
- [Блок 2 — ...]: ...

**10. ТЕКСТЫ**
- Заголовок: "..."
- Подзаголовки: "..."
- Основные факты/статистика
- Примечание/footnote

**11. ВИЗУАЛЬНЫЕ ЭЛЕМЕНТЫ**
- Иконки: что и где
- Изображения/Иллюстрации: описание
- Графики/Диаграммы: (если нужно)
- Декоративные элементы

**12. CTA**
Призыв к действию (если необходимо)

**13. ДОПОЛНИТЕЛЬНЫЕ ПРИМЕЧАНИЯ**
Важные заметки для дизайнера

Все тексты пиши на русском языке. ТЗ должно быть профессиональным и написано так, чтобы дизайнер мог сразу приступить к работе."""


def split_text(text: str, max_len: int = 2000) -> list[str]:
    chunks = []
    while len(text) > max_len:
        cut = text.rfind("\n", 0, max_len)
        if cut == -1:
            cut = max_len
        chunks.append(text[:cut])
        text = text[cut:].lstrip("\n")
    if text:
        chunks.append(text)
    return chunks


def save_to_notion(topic: str, tz_text: str, lang: str) -> str:
    lang_label = "O'zbek" if lang == "uz" else "Русский"
    title = f"TZ: {topic[:80]}"

    meta = (
        f"📅 {datetime.now().strftime('%d.%m.%Y %H:%M')}\n"
        f"🌐 Til/Язык: {lang_label}\n"
        f"📝 Mavzu/Тема: {topic}"
    )

    children = [
        {
            "object": "block",
            "type": "callout",
            "callout": {
                "rich_text": [{"type": "text", "text": {"content": meta}}],
                "icon": {"emoji": "📋"},
                "color": "blue_background",
            },
        },
        {"object": "block", "type": "divider", "divider": {}},
    ]

    for chunk in split_text(tz_text):
        children.append({
            "object": "block",
            "type": "paragraph",
            "paragraph": {
                "rich_text": [{"type": "text", "text": {"content": chunk}}]
            },
        })

    response = notion.pages.create(
        parent={"database_id": NOTION_DATABASE_ID},
        properties={
            "Name": {"title": [{"text": {"content": title}}]}
        },
        children=children,
    )

    page_id = response["id"].replace("-", "")
    return f"https://notion.so/{page_id}"


def lang_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("🇺🇿 O'zbek", callback_data="lang_uz"),
        InlineKeyboardButton("🇷🇺 Русский", callback_data="lang_ru"),
    ]])


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Salom! Infografik TZ Generator botga xush kelibsiz!\n\n"
        "Tilni tanlang / Выберите язык:",
        reply_markup=lang_keyboard(),
    )


async def cmd_lang(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Tilni tanlang / Выберите язык:",
        reply_markup=lang_keyboard(),
    )


async def cb_lang(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    lang = query.data.split("_")[1]
    user_lang[query.from_user.id] = lang

    if lang == "uz":
        text = (
            "✅ Til tanlandi: O'zbek\n\n"
            "📝 Infografik mavzuni yozing!\n\n"
            "Masalan:\n"
            "• Suv iste'molining ahamiyati\n"
            "• O'zbekistonda startap ekotizimi\n"
            "• Sog'lom ovqatlanish qoidalari"
        )
    else:
        text = (
            "✅ Язык выбран: Русский\n\n"
            "📝 Напишите тему инфографики!\n\n"
            "Например:\n"
            "• Важность потребления воды\n"
            "• Стартап-экосистема Узбекистана\n"
            "• Правила здорового питания"
        )

    await query.edit_message_text(text)


async def cb_new_tz(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    lang = user_lang.get(query.from_user.id, "uz")
    text = "📝 Yangi mavzuni yozing:" if lang == "uz" else "📝 Напишите новую тему:"
    await query.edit_message_text(text)


async def handle_topic(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    topic = update.message.text.strip()

    if user_id not in user_lang:
        await update.message.reply_text(
            "Avval tilni tanlang / Сначала выберите язык:",
            reply_markup=lang_keyboard(),
        )
        return

    lang = user_lang[user_id]
    wait_text = "⏳ TZ yaratilmoqda... Bir oz kuting." if lang == "uz" else "⏳ Генерирую ТЗ... Подождите."
    processing = await update.message.reply_text(wait_text)

    try:
        response = gemini.generate_content(build_prompt(topic, lang))
        tz_text = response.text

        try:
            notion_url = save_to_notion(topic, tz_text, lang)
            notion_ok = True
        except Exception as e:
            logger.error("Notion error: %s", e)
            notion_url = None
            notion_ok = False

        await processing.delete()

        header = (
            f"✅ *TZ tayyor!*\n📌 Mavzu: {topic}\n\n"
            if lang == "uz"
            else f"✅ *ТЗ готово!*\n📌 Тема: {topic}\n\n"
        )

        full = header + tz_text
        if len(full) <= 4096:
            await update.message.reply_text(full, parse_mode="Markdown")
        else:
            await update.message.reply_text(header, parse_mode="Markdown")
            for part in split_text(tz_text, 4000):
                await update.message.reply_text(part)

        if notion_ok:
            footer = f"📎 Notion'ga saqlandi:\n{notion_url}" if lang == "uz" else f"📎 Сохранено в Notion:\n{notion_url}"
        else:
            footer = "⚠️ Notion'ga saqlashda xato." if lang == "uz" else "⚠️ Ошибка при сохранении в Notion."

        btn_label = "🔄 Yangi TZ" if lang == "uz" else "🔄 Новое ТЗ"
        await update.message.reply_text(
            footer,
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton(btn_label, callback_data="new_tz")
            ]]),
        )

    except Exception as e:
        logger.error("Generation error: %s", e)
        err = "❌ Xato yuz berdi. Qaytadan urinib ko'ring." if lang == "uz" else "❌ Произошла ошибка. Попробуйте ещё раз."
        await processing.edit_text(err)


def main():
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("lang", cmd_lang))
    app.add_handler(CommandHandler("language", cmd_lang))
    app.add_handler(CallbackQueryHandler(cb_lang, pattern="^lang_"))
    app.add_handler(CallbackQueryHandler(cb_new_tz, pattern="^new_tz$"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_topic))
    logger.info("Bot started.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
