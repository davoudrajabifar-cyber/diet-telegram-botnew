# =========================================
# Telegram Diet Bot - Webhook + Zarinpal
# Free Render Web Service
# =========================================

import os
import logging
import requests
from flask import Flask, request
from telegram import (
    Update, ReplyKeyboardMarkup,
    InlineKeyboardMarkup, InlineKeyboardButton
)
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    ConversationHandler, ContextTypes,
    CallbackQueryHandler, filters
)

# ---------- CONFIG ----------
BOT_TOKEN = os.getenv("BOT_TOKEN")
MERCHANT_ID = os.getenv("MERCHANT_ID")
BASE_URL = os.getenv("BASE_URL")  # https://your-app.onrender.com
AMOUNT = 280000  # تومان

# ---------- LOG ----------
logging.basicConfig(level=logging.INFO)

# ---------- FSM STATES ----------
HEIGHT, WEIGHT, AGE, GENDER, PREMIUM = range(5)

# ---------- FLASK ----------
flask_app = Flask(__name__)

# ---------- TELEGRAM APP ----------
tg_app = Application.builder().token(BOT_TOKEN).build()

# ---------- UTIL ----------
def normalize_number(text):
    persian = "۰۱۲۳۴۵۶۷۸۹"
    english = "0123456789"
    for p, e in zip(persian, english):
        text = text.replace(p, e)
    return text.strip()

def calculate_bmi(weight, height):
    h = height / 100
    return round(weight / (h * h), 1)

def bmi_status(bmi):
    if bmi < 18.5: return "کمبود وزن"
    if bmi < 25: return "نرمال"
    if bmi < 30: return "اضافه وزن"
    return "چاقی"

# ---------- DIETS ----------
def free_diet(status):
    return f"""
🥗 رژیم رایگان ۷ روزه
وضعیت شما: {status}

صبحانه: تخم‌مرغ + نان سبوس‌دار
ناهار: غذای کم‌چرب
شام: سالاد

🔒 برای رژیم حرفه‌ای ۱۴ یا ۳۰ روزه پرداخت لازم است
"""

def premium_diet(days, status):
    return f"""
🔥 رژیم حرفه‌ای {days} روزه
وضعیت: {status}

✔️ برنامه روزبه‌روز
✔️ کاهش وزن اصولی
✔️ توصیه ورزشی

(نمونه)
روز 1:
صبحانه: شیر + خرما
ناهار: مرغ + برنج قهوه‌ای
شام: سوپ

موفق باشی 🌱
"""

# ---------- ZARINPAL ----------
def create_payment_link(description):
    data = {
        "merchant_id": MERCHANT_ID,
        "amount": AMOUNT * 10,  # ریال
        "description": description,
        "callback_url": f"{BASE_URL}/verify"
    }
    r = requests.post(
        "https://api.zarinpal.com/pg/v4/payment/request.json",
        json=data,
        timeout=10
    )
    res = r.json()
    if res.get("data", {}).get("code") == 100:
        authority = res["data"]["authority"]
        return f"https://www.zarinpal.com/pg/StartPay/{authority}"
    return None

# ---------- BOT HANDLERS ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("سلام 👋\nقد (سانتی‌متر):")
    return HEIGHT

async def get_height(update, context):
    try:
        context.user_data["height"] = int(normalize_number(update.message.text))
        await update.message.reply_text("وزن (کیلوگرم):")
        return WEIGHT
    except:
        await update.message.reply_text("❌ قد نامعتبر")
        return HEIGHT

async def get_weight(update, context):
    try:
        context.user_data["weight"] = int(normalize_number(update.message.text))
        await update.message.reply_text("سن:")
        return AGE
    except:
        await update.message.reply_text("❌ وزن نامعتبر")
        return WEIGHT

async def get_age(update, context):
    try:
        context.user_data["age"] = int(normalize_number(update.message.text))
        await update.message.reply_text(
            "جنسیت:",
            reply_markup=ReplyKeyboardMarkup(
                [["مرد", "زن"]],
                resize_keyboard=True
            )
        )
        return GENDER
    except:
        return AGE

async def get_gender(update, context):
    h = context.user_data["height"]
    w = context.user_data["weight"]
    bmi = calculate_bmi(w, h)
    status = bmi_status(bmi)
    context.user_data["status"] = status

    await update.message.reply_text(free_diet(status))

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("🔒 رژیم ۱۴ روزه – ۲۸۰ هزار", callback_data="14")],
        [InlineKeyboardButton("🔒 رژیم ۳۰ روزه – ۲۸۰ هزار", callback_data="30")]
    ])
    await update.message.reply_text(
        "رژیم حرفه‌ای:",
        reply_markup=keyboard
    )
    return PREMIUM

async def premium_choice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    days = query.data
    context.user_data["days"] = days

    link = create_payment_link(f"رژیم حرفه‌ای {days} روزه")
    if link:
        await query.message.reply_text(
            f"💳 مبلغ: {AMOUNT:,} تومان\n"
            f"لینک پرداخت:\n{link}\n\n"
            "پس از پرداخت به همین صفحه برمی‌گردید."
        )
    else:
        await query.message.reply_text("❌ خطا در اتصال به زرین‌پال")

    return ConversationHandler.END

# ---------- VERIFY ROUTE ----------
@flask_app.route("/verify")
def verify_payment():
    return "پرداخت انجام شد. به تلگرام برگردید."

# ---------- WEBHOOK ----------
@flask_app.route("/webhook", methods=["POST"])
async def webhook():
    update = Update.de_json(request.get_json(force=True), tg_app.bot)
    await tg_app.process_update(update)
    return "ok"

@flask_app.route("/")
def home():
    return "Bot is alive ✅"

# ---------- SETUP ----------
async def setup_webhook():
    await tg_app.bot.set_webhook(f"{BASE_URL}/webhook")

def main():
    tg_app.add_handler(
        ConversationHandler(
            entry_points=[CommandHandler("start", start)],
            states={
                HEIGHT: [MessageHandler(filters.TEXT, get_height)],
                WEIGHT: [MessageHandler(filters.TEXT, get_weight)],
                AGE: [MessageHandler(filters.TEXT, get_age)],
                GENDER: [MessageHandler(filters.TEXT, get_gender)],
                PREMIUM: [CallbackQueryHandler(premium_choice)],
            },
            fallbacks=[]
        )
    )

    import asyncio
    asyncio.run(setup_webhook())

    flask_app.run(host="0.0.0.0", port=10000)

if __name__ == "__main__":
    main()
