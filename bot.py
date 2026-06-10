import os
import asyncio
import logging
from telegram import Bot, Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, ContextTypes
from telegram.constants import ParseMode
from analyzer import MarketAnalyzer

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
CHANNEL_ID     = os.environ.get("CHANNEL_ID", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
SCAN_INTERVAL  = int(os.environ.get("SCAN_INTERVAL", "1800"))
LBANK_URL      = os.environ.get("LBANK_URL",   "https://www.lbank.com")
DELTAFX_URL    = os.environ.get("DELTAFX_URL", "https://deltafx.com")

FOREX_SYMBOLS  = ["XAUUSD","EURUSD","GBPUSD","USDJPY","AUDUSD","USDCAD","USDCHF","NZDUSD"]
CRYPTO_SYMBOLS = ["BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT","XRPUSDT","ADAUSDT","DOGEUSDT",
                  "TRXUSDT","DOTUSDT","MATICUSDT","AVAXUSDT","LINKUSDT","ATOMUSDT","LTCUSDT",
                  "TONUSDT","SHIBUSDT","UNIUSDT","XLMUSDT","NEARUSDT","BCHUSDT"]
ALL_SYMBOLS    = FOREX_SYMBOLS + CRYPTO_SYMBOLS
VALID_SYMBOLS  = set(ALL_SYMBOLS)

def referral_buttons() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("🏦 LBank — کپی‌تریدینگ",      url=LBANK_URL),
        InlineKeyboardButton("💰 DeltaFX — بونوس ۱۰۰٪", url=DELTAFX_URL),
    ]])

def score_bar(score: int) -> str:
    filled = round(score / 10)
    return "█" * filled + "░" * (10 - filled)

def format_signal(data: dict, symbol: str) -> str:
    sig   = data.get("signal", "NEUTRAL")
    score = data.get("score", 0)

    if sig == "BUY":
        sig_line = "🟢 <b>BUY — خرید</b>"
    elif sig == "SELL":
        sig_line = "🔴 <b>SELL — فروش</b>"
    else:
        sig_line = "⚪ <b>NEUTRAL — بی‌طرف</b>"

    tp3_line = f"🏆 TP3:      <code>{data.get('tp3','—')}</code>\n" if data.get('tp3') else ""

    return (
        f"📊 <b>{symbol}</b> — {sig_line}\n"
        f"⭐ امتیاز: <b>{score}/100</b>  {score_bar(score)}\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"💬 <b>دیدگاه:</b> {data.get('outlook','—')}\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"🎯 ورود:     <code>{data.get('entry','—')}</code>\n"
        f"🛑 حد ضرر:  <code>{data.get('sl','—')}</code>\n"
        f"✅ TP1:      <code>{data.get('tp1','—')}</code>\n"
        f"🎯 TP2:      <code>{data.get('tp2','—')}</code>\n"
        f"{tp3_line}"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"⏱ {data.get('timeframe','—')}  |  📐 {data.get('strategy','—')}  |  ⚖️ RR {data.get('rr','—')}\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"📌 <b>دلایل:</b> {data.get('reasons','—')}\n\n"
        f"<blockquote>{data.get('narrative','—')}</blockquote>\n\n"
        f"💡 <b>توصیه:</b> {data.get('advice','—')}\n"
        f"━━━━━━━━━━━━━━━━━━━━━"
    )

# ── /start ────────────────────────────────────────────────────────────
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton("🏦 LBank",   url=LBANK_URL),
        InlineKeyboardButton("💰 DeltaFX", url=DELTAFX_URL),
    ]])
    await update.message.reply_text(
        "👋 <b>سلام! ربات سیگنال فارکس و کریپتو</b>\n\n"
        "━━━━━━━━━━━━━━━━━━━━━\n"
        "🔍 <code>/analyze XAUUSD</code> — تحلیل هر نماد\n"
        "📋 <code>/symbols</code> — لیست نمادها\n"
        "📡 اسکن خودکار هر ۳۰ دقیقه\n"
        "━━━━━━━━━━━━━━━━━━━━━\n"
        "سیگنال‌های بالای ۷۰ به کانال ارسال میشه.\n"
        "برای تحلیل هر نماد کافیه بنویسی:\n"
        "<code>/analyze BTCUSDT</code>",
        parse_mode=ParseMode.HTML,
        reply_markup=kb
    )

# ── /symbols ──────────────────────────────────────────────────────────
async def cmd_symbols(update: Update, context: ContextTypes.DEFAULT_TYPE):
    f = "  ".join(f"<code>{s}</code>" for s in FOREX_SYMBOLS)
    c = "  ".join(f"<code>{s}</code>" for s in CRYPTO_SYMBOLS)
    await update.message.reply_text(
        f"📋 <b>نمادهای پشتیبانی‌شده</b>\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"💱 <b>فارکس:</b>\n{f}\n\n"
        f"🪙 <b>کریپتو:</b>\n{c}\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"مثال: <code>/analyze EURUSD</code>",
        parse_mode=ParseMode.HTML
    )

# ── /analyze ──────────────────────────────────────────────────────────
async def cmd_analyze(update: Update, context: ContextTypes.DEFAULT_TYPE):
    analyzer = context.bot_data["analyzer"]

    if not context.args:
        await update.message.reply_text(
            "⚠️ نماد رو بنویس!\nمثال: <code>/analyze XAUUSD</code>",
            parse_mode=ParseMode.HTML
        )
        return

    symbol = context.args[0].upper().strip()

    if symbol not in VALID_SYMBOLS:
        await update.message.reply_text(
            f"❌ نماد <b>{symbol}</b> پشتیبانی نمیشه.\n/symbols برای لیست کامل",
            parse_mode=ParseMode.HTML
        )
        return

    waiting = await update.message.reply_text(
        f"⏳ در حال تحلیل <b>{symbol}</b> ...\nلطفاً چند ثانیه صبر کن.",
        parse_mode=ParseMode.HTML
    )

    try:
        result = await analyzer.analyze(symbol)
        if not result:
            await waiting.edit_text(f"❌ خطا در دریافت داده برای {symbol}. دوباره امتحان کن.")
            return
        msg = format_signal(result, symbol)
        await waiting.edit_text(msg, parse_mode=ParseMode.HTML, reply_markup=referral_buttons())
    except Exception as e:
        logger.error(f"analyze error {symbol}: {e}")
        await waiting.edit_text("❌ خطایی پیش اومد. دوباره امتحان کن.")

# ── Auto scan ─────────────────────────────────────────────────────────
async def auto_scan(bot: Bot, analyzer: MarketAnalyzer):
    logger.info("=== Auto scan started ===")
    signals_sent = 0

    for symbol in ALL_SYMBOLS:
        try:
            result = await analyzer.analyze(symbol)
            if result and result.get("signal") in ("BUY","SELL") and result.get("score", 0) >= 70:
                msg = format_signal(result, symbol)
                await bot.send_message(
                    chat_id=CHANNEL_ID,
                    text=msg,
                    parse_mode=ParseMode.HTML,
                    reply_markup=referral_buttons()
                )
                signals_sent += 1
                logger.info(f"  ✅ {symbol} {result['signal']} score={result['score']}")
                await asyncio.sleep(4)
            else:
                sig   = result.get("signal","?") if result else "err"
                score = result.get("score","?")  if result else "?"
                logger.info(f"  ⏭  {symbol} {sig} score={score}")
        except Exception as e:
            logger.error(f"  ❌ {symbol}: {e}")

    if signals_sent == 0:
        await bot.send_message(
            chat_id=CHANNEL_ID,
            text=(
                "📡 <b>اسکن بازار انجام شد</b>\n"
                "━━━━━━━━━━━━━━━━━━━━━\n"
                "🔍 هیچ ستاپ با کیفیت بالا یافت نشد.\n"
                "⏳ اسکن بعدی ۳۰ دقیقه دیگر.\n"
                "━━━━━━━━━━━━━━━━━━━━━\n"
                "برای تحلیل لحظه‌ای: <code>/analyze XAUUSD</code>"
            ),
            parse_mode=ParseMode.HTML,
            reply_markup=referral_buttons()
        )
    logger.info(f"=== Scan done — {signals_sent} signals ===")

async def scan_loop(app: Application):
    await asyncio.sleep(10)  # wait for bot to fully start
    while True:
        try:
            await auto_scan(app.bot, app.bot_data["analyzer"])
        except Exception as e:
            logger.error(f"Scan loop error: {e}")
        logger.info(f"⏳ Next scan in {SCAN_INTERVAL}s")
        await asyncio.sleep(SCAN_INTERVAL)

# ── Main ──────────────────────────────────────────────────────────────
def main():
    if not all([TELEGRAM_TOKEN, CHANNEL_ID, GEMINI_API_KEY]):
        logger.error("MISSING ENV VARS: TELEGRAM_TOKEN, CHANNEL_ID, GEMINI_API_KEY")
        return

    analyzer = MarketAnalyzer(api_key=GEMINI_API_KEY)
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.bot_data["analyzer"] = analyzer

    app.add_handler(CommandHandler("start",   cmd_start))
    app.add_handler(CommandHandler("symbols", cmd_symbols))
    app.add_handler(CommandHandler("analyze", cmd_analyze))

    async def post_init(application: Application):
        asyncio.ensure_future(scan_loop(application))

    app.post_init = post_init
    logger.info("🚀 Signal Bot started")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
