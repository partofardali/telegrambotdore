import logging
import jdatetime
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
)

# فعال‌سازی لاگ‌ها برای اشکال‌یابی بهتر
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

# تعریف مراحل جدید مکالمه
SELECTING_TOPICS, SELECTING_DATES, SELECTING_TIMES, CONFIRMATION = range(4)

# تعریف مباحث و زنگ‌ها
TOPICS = ["جبر", "نظریه اعداد", "ترکیبیات", "هندسه"]
TIME_SLOTS = [f"زنگ {i}" for i in range(1, 6)]

# --- توابع کمکی برای ساخت دکمه‌های شیشه‌ای ---

def get_topics_keyboard(selected_topics: list) -> InlineKeyboardMarkup:
    """کیبورد انتخاب مباحث را می‌سازد."""
    keyboard = []
    row = [InlineKeyboardButton(f"✅ {t}" if t in selected_topics else t, callback_data=f"topic_{t}") for t in TOPICS]
    keyboard.append(row[0:2])
    keyboard.append(row[2:4])
    keyboard.append([InlineKeyboardButton("مرحله بعد: انتخاب تاریخ >>", callback_data="done_topics")])
    return InlineKeyboardMarkup(keyboard)

def get_dates_keyboard(schedule: dict) -> InlineKeyboardMarkup:
    """کیبورد انتخاب تاریخ‌های ۱۴ روز آینده را می‌سازد."""
    keyboard = []
    today = jdatetime.date.today()
    row = []
    for i in range(14):
        date_obj = today + jdatetime.timedelta(days=i)
        date_str_display = date_obj.strftime("%A - %d %B")
        date_str_callback = date_obj.strftime("%Y-%m-%d")
        
        text = f"✅ {date_str_display}" if date_str_callback in schedule else date_str_display
        row.append(InlineKeyboardButton(text, callback_data=f"date_{date_str_callback}"))
        
        if len(row) == 2:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)
    keyboard.append([InlineKeyboardButton("مرحله بعد: انتخاب زنگ‌ها >>", callback_data="done_dates")])
    return InlineKeyboardMarkup(keyboard)

def get_times_keyboard(schedule: dict, current_date: str) -> InlineKeyboardMarkup:
    """کیبورد انتخاب زنگ‌ها برای یک تاریخ مشخص را می‌سازد."""
    keyboard = []
    selected_times = schedule.get(current_date, [])
    
    row = [InlineKeyboardButton(f"✅ {t}" if t in selected_times else t, callback_data=f"time_{t}") for t in TIME_SLOTS]
    keyboard.append(row)
    
    keyboard.append([InlineKeyboardButton("ثبت زنگ‌ها برای این روز", callback_data="done_times")])
    return InlineKeyboardMarkup(keyboard)

# --- توابع اصلی ربات ---

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """پاسخ به دستور /start"""
    await update.message.reply_text(
        "سلام! به ربات برنامه‌ریزی درسی خوش آمدید.\n"
        "برای ثبت یک برنامه جدید، از دستور /new_plan استفاده کنید."
    )

async def new_plan(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """شروع فرآیند جدید برنامه‌ریزی."""
    context.user_data.clear()
    context.user_data['selected_topics'] = []
    # ساختار جدید برای ذخیره تاریخ و زنگ‌ها
    context.user_data['schedule'] = {}

    keyboard = get_topics_keyboard([])
    await update.message.reply_text("مرحله ۱ از ۴: لطفاً مباحث مورد نظر را انتخاب کنید:", reply_markup=keyboard)
    return SELECTING_TOPICS

async def select_topic_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """پردازش انتخاب مباحث."""
    query = update.callback_query
    await query.answer()
    
    callback_data = query.data
    
    if callback_data == "done_topics":
        if not context.user_data['selected_topics']:
            await query.answer(text="لطفاً حداقل یک مبحث را انتخاب کنید.", show_alert=True)
            return SELECTING_TOPICS
        
        keyboard = get_dates_keyboard({})
        await query.edit_message_text(
            text="مرحله ۲ از ۴: عالی! حالا تاریخ‌های مورد نظر خود را انتخاب کنید:",
            reply_markup=keyboard
        )
        return SELECTING_DATES

    topic = callback_data.split("_")[1]
    if topic in context.user_data['selected_topics']:
        context.user_data['selected_topics'].remove(topic)
    else:
        context.user_data['selected_topics'].append(topic)
    
    await query.edit_message_reply_markup(reply_markup=get_topics_keyboard(context.user_data['selected_topics']))
    return SELECTING_TOPICS

async def select_date_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """پردازش انتخاب تاریخ."""
    query = update.callback_query
    await query.answer()

    callback_data = query.data
    
    if callback_data == "done_dates":
        if not context.user_data['schedule']:
            await query.answer(text="لطفاً حداقل یک تاریخ را انتخاب کنید.", show_alert=True)
            return SELECTING_DATES
        
        # لیست تاریخ‌ها را برای پردازش در مرحله بعد ذخیره می‌کنیم
        sorted_dates = sorted(context.user_data['schedule'].keys())
        context.user_data['dates_to_process'] = sorted_dates
        
        # شروع مرحله انتخاب زنگ برای اولین تاریخ
        return await ask_for_times(update, context)

    date_str = callback_data.split("_", 1)[1]
    if date_str in context.user_data['schedule']:
        del context.user_data['schedule'][date_str]
    else:
        context.user_data['schedule'][date_str] = [] # با لیست خالی برای زنگ‌ها مقداردهی اولیه می‌شود
        
    await query.edit_message_reply_markup(reply_markup=get_dates_keyboard(context.user_data['schedule']))
    return SELECTING_DATES

async def ask_for_times(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """پیام انتخاب زنگ را برای تاریخ بعدی در صف نمایش می‌دهد."""
    query = update.callback_query # برای ویرایش پیام قبلی
    
    dates_to_process = context.user_data.get('dates_to_process', [])
    if not dates_to_process:
        # اگر تاریخی برای پردازش نمانده بود، به مرحله تایید نهایی می‌رویم
        return await show_confirmation(update, context)

    current_date = dates_to_process.pop(0) # اولین تاریخ را از لیست برداشته و پردازش می‌کنیم
    context.user_data['current_date_for_times'] = current_date
    
    date_obj = jdatetime.datetime.strptime(current_date, "%Y-%m-%d").date()
    date_display = date_obj.strftime("%A - %d %B")

    text = f"مرحله ۳ از ۴: لطفاً زنگ‌های مورد نظر را برای تاریخ *{date_display}* انتخاب کنید:"
    keyboard = get_times_keyboard(context.user_data['schedule'], current_date)
    
    # پیام قبلی (انتخاب تاریخ) را ویرایش می‌کند
    await query.edit_message_text(text=text, reply_markup=keyboard, parse_mode='Markdown')
    return SELECTING_TIMES

async def select_time_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """پردازش انتخاب زنگ."""
    query = update.callback_query
    await query.answer()

    callback_data = query.data
    current_date = context.user_data['current_date_for_times']

    if callback_data == "done_times":
        if not context.user_data['schedule'][current_date]:
            await query.answer("حداقل یک زنگ برای این روز انتخاب کنید.", show_alert=True)
            return SELECTING_TIMES
        # به سراغ تاریخ بعدی می‌رویم
        return await ask_for_times(update, context)

    time_slot = callback_data.split("_", 1)[1]
    selected_times = context.user_data['schedule'][current_date]
    
    if time_slot in selected_times:
        selected_times.remove(time_slot)
    else:
        selected_times.append(time_slot)
        selected_times.sort() # مرتب‌سازی زنگ‌ها
        
    await query.edit_message_reply_markup(reply_markup=get_times_keyboard(context.user_data['schedule'], current_date))
    return SELECTING_TIMES

async def show_confirmation(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """نمایش خلاصه اطلاعات برای تایید نهایی."""
    query = update.callback_query
    
    topics = "\n- ".join(context.user_data['selected_topics'])
    
    schedule_lines = []
    for date_str in sorted(context.user_data['schedule'].keys()):
        date_obj = jdatetime.datetime.strptime(date_str, "%Y-%m-%d").date()
        date_display = date_obj.strftime("%A - %d %B")
        times_display = "، ".join(context.user_data['schedule'][date_str])
        if times_display: # فقط در صورتی که زنگی انتخاب شده باشد نمایش بده
            schedule_lines.append(f"*- {date_display}:* {times_display}")

    schedule_text = "\n".join(schedule_lines)

    summary_text = (
        f"مرحله ۴ از ۴: لطفاً اطلاعات زیر را تایید کنید:\n\n"
        f"📚 *مباحث انتخابی:*\n- {topics}\n\n"
        f"📅 *برنامه زمانی:*\n{schedule_text}\n\n"
        "آیا اطلاعات صحیح است؟"
    )
    
    keyboard = [
        [InlineKeyboardButton("✅ تایید و ذخیره", callback_data="confirm")],
        [InlineKeyboardButton("❌ لغو و شروع مجدد", callback_data="cancel")],
    ]
    await query.edit_message_text(text=summary_text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode='Markdown')
    return CONFIRMATION

async def confirmation_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """پردازش تایید یا لغو نهایی."""
    query = update.callback_query
    await query.answer()

    if query.data == "confirm":
        # اینجا می‌توانید اطلاعات را در پایگاه داده یا فایل ذخیره کنید
        final_data = {
            "user_id": query.from_user.id,
            "topics": context.user_data['selected_topics'],
            "schedule": context.user_data['schedule']
        }
        logger.info(f"اطلاعات ذخیره شد: {final_data}")
        await query.edit_message_text("✅ برنامه شما با موفقیت ثبت شد!")
    
    else: # query.data == "cancel"
        await query.edit_message_text("❌ عملیات لغو شد. برای شروع مجدد /new_plan را بزنید.")

    context.user_data.clear()
    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """لغو مکالمه در هر مرحله‌ای."""
    # این تابع زمانی فراخوانی می‌شود که کاربر دستوری مثل /cancel را تایپ کند
    await update.message.reply_text("عملیات لغو شد. برای شروع مجدد /new_plan را بزنید.")
    context.user_data.clear()
    return ConversationHandler.END

def main() -> None:
    """شروع به کار ربات."""
    TOKEN = "8084416794:AAEdxhViOkbikQQyRBF2jZP8umF4dcaSnQ4" # توکن ربات خود را اینجا قرار دهید
    application = Application.builder().token(TOKEN).build()

    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("new_plan", new_plan)],
        states={
            SELECTING_TOPICS: [CallbackQueryHandler(select_topic_callback)],
            SELECTING_DATES: [CallbackQueryHandler(select_date_callback)],
            SELECTING_TIMES: [CallbackQueryHandler(select_time_callback)],
            CONFIRMATION: [CallbackQueryHandler(confirmation_callback)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    application.add_handler(CommandHandler("start", start))
    application.add_handler(conv_handler)

    print("ربات در حال اجرا است...")
    application.run_polling()

if __name__ == "__main__":
    main()