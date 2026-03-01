import logging
import json
import os
from datetime import datetime
from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
)
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, filters, ContextTypes, ConversationHandler
)

# ========================
# CONFIGURATION
# ========================
BOT_TOKEN = "8688977351:AAFko3pxnixdXcpNNpB_z47ulwL0aaePka4"
ADMIN_IDS = [7609813147]  # Replace with your Telegram user ID(s)
WEBAPP_URL = "https://shimmering-souffle-2d3fa5.netlify.app"  # URL где хостится Mini App
DATA_FILE = "data.json"

# States
(
    MAIN_MENU, SELECT_CARD, ENTER_AMOUNT, CONFIRM_PAYMENT,
    ADMIN_MENU, ADMIN_ADD_CARD, ADMIN_EDIT_CARD, ADMIN_DELETE_CARD
) = range(8)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ========================
# DATA MANAGEMENT
# ========================

def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"cards": [], "users": {}, "transactions": []}

def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def get_user(data, user_id):
    uid = str(user_id)
    if uid not in data["users"]:
        data["users"][uid] = {
            "total_sent": 0,
            "transactions_count": 0,
            "first_seen": datetime.now().strftime("%d.%m.%Y")
        }
    return data["users"][uid]

# ========================
# KEYBOARDS
# ========================

def main_menu_kb(is_admin=False):
    admin_param = "?admin=1" if is_admin else ""
    buttons = [
        [InlineKeyboardButton("🚀 Открыть PayBot App", web_app=WebAppInfo(url=WEBAPP_URL + admin_param))],
        [InlineKeyboardButton("💸 Отправить деньги", callback_data="send_money")],
        [InlineKeyboardButton("👤 Мой профиль", callback_data="profile"),
         InlineKeyboardButton("📊 Статистика", callback_data="stats")],
    ]
    if is_admin:
        buttons.append([InlineKeyboardButton("⚙️ Админ-панель", callback_data="admin_panel")])
    return InlineKeyboardMarkup(buttons)

def admin_menu_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ Добавить карту", callback_data="admin_add")],
        [InlineKeyboardButton("📋 Список карт", callback_data="admin_list")],
        [InlineKeyboardButton("✏️ Редактировать карту", callback_data="admin_edit")],
        [InlineKeyboardButton("🗑 Удалить карту", callback_data="admin_delete")],
        [InlineKeyboardButton("📊 Полная статистика", callback_data="admin_stats")],
        [InlineKeyboardButton("◀️ Назад", callback_data="back_main")],
    ])

def cards_kb(data, prefix="pay_"):
    buttons = []
    for i, card in enumerate(data["cards"]):
        label = f"💳 {card['name']} — {card['number'][-4:]}"
        buttons.append([InlineKeyboardButton(label, callback_data=f"{prefix}{i}")])
    buttons.append([InlineKeyboardButton("◀️ Назад", callback_data="back_main")])
    return InlineKeyboardMarkup(buttons)

def back_kb(target="back_main"):
    return InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data=target)]])

# ========================
# FORMATTERS
# ========================

def fmt_card(card):
    return (
        f"💳 *{card['name']}*\n"
        f"Номер: `{card['number']}`\n"
        f"Банк: {card.get('bank', 'Не указан')}\n"
        f"Владелец: {card.get('owner', 'Не указан')}"
    )

def welcome_text(user):
    name = user.first_name or "пользователь"
    return (
        f"👋 Привет, *{name}*!\n\n"
        f"🏦 *Платёжный бот*\n"
        f"────────────────\n"
        f"Здесь вы можете быстро отправить\n"
        f"деньги на нужную карту.\n\n"
        f"Выберите действие ниже 👇"
    )

# ========================
# HANDLERS
# ========================

async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    data = load_data()
    get_user(data, update.effective_user.id)
    save_data(data)

    kb = main_menu_kb(is_admin=(update.effective_user.id in ADMIN_IDS))

    await update.message.reply_text(
        welcome_text(update.effective_user),
        reply_markup=kb,
        parse_mode="Markdown"
    )
    return MAIN_MENU

async def button_handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    db = load_data()
    user_id = query.from_user.id

    # ── MAIN MENU ──────────────────────────────
    if data == "back_main":
        kb = main_menu_kb(is_admin=(user_id in ADMIN_IDS))
        await query.edit_message_text(
            welcome_text(query.from_user),
            reply_markup=kb,
            parse_mode="Markdown"
        )
        ctx.user_data.clear()
        return MAIN_MENU

    # ── SEND MONEY ────────────────────────────
    elif data == "send_money":
        if not db["cards"]:
            await query.edit_message_text(
                "❌ *Нет доступных карт*\n\nОбратитесь к администратору.",
                reply_markup=back_kb(),
                parse_mode="Markdown"
            )
            return MAIN_MENU
        await query.edit_message_text(
            "💳 *Выберите карту для перевода:*",
            reply_markup=cards_kb(db),
            parse_mode="Markdown"
        )
        return SELECT_CARD

    elif data.startswith("pay_"):
        idx = int(data.split("_")[1])
        card = db["cards"][idx]
        ctx.user_data["selected_card_idx"] = idx
        await query.edit_message_text(
            f"✅ Выбрана карта:\n\n{fmt_card(card)}\n\n"
            f"💰 *Введите сумму перевода* (в рублях):",
            reply_markup=back_kb("send_money"),
            parse_mode="Markdown"
        )
        return ENTER_AMOUNT

    # ── PROFILE ───────────────────────────────
    elif data == "profile":
        user = get_user(db, user_id)
        name = query.from_user.first_name or "—"
        username = f"@{query.from_user.username}" if query.from_user.username else "не указан"
        total = user["total_sent"]
        count = user["transactions_count"]
        avg = round(total / count) if count > 0 else 0

        # find personal record
        personal_txs = [t for t in db["transactions"] if t["user_id"] == user_id]
        record = max((t["amount"] for t in personal_txs), default=0)

        no_txs_line = "_Профитов пока нет._" if count == 0 else f"_Последний: {personal_txs[-1]['amount']:,} ₽ · {personal_txs[-1]['date']}_"

        text = (
            f"┌─────────────────────┐\n"
            f"│      💳 *PayBot*       │\n"
            f"└─────────────────────┘\n\n"
            f"👤 *{name}*\n"
            f"├ Username: {username}\n"
            f"└ ID: `{user_id}`\n\n"
            f"📊 *Статистика за всё время:*\n"
            f"┌ 💰 Сумма профитов: *{total:,} ₽*\n"
            f"├ 🔢 Кол-во профитов: *{count}*\n"
            f"├ 📈 Средний профит: *{avg:,} ₽*\n"
            f"├ 🏆 Рекорд: *{record:,} ₽*\n"
            f"└ 📅 С нами с: *{user['first_seen']}*\n\n"
            f"💬 {no_txs_line}"
        )
        await query.edit_message_text(text, reply_markup=back_kb(), parse_mode="Markdown")
        return MAIN_MENU

    # ── GLOBAL STATS ──────────────────────────
    elif data == "stats":
        total = sum(t["amount"] for t in db["transactions"])
        count = len(db["transactions"])
        users_count = len(db["users"])
        avg = round(total / count) if count > 0 else 0

        top_users = sorted(db["users"].items(), key=lambda x: x[1]["total_sent"], reverse=True)[:3]

        text = (
            f"┌─────────────────────┐\n"
            f"│    📊 *Статистика*     │\n"
            f"└─────────────────────┘\n\n"
            f"┌ 👥 Пользователей: *{users_count}*\n"
            f"├ 🔢 Всего переводов: *{count}*\n"
            f"├ 💰 Общая сумма: *{total:,} ₽*\n"
            f"└ 📈 Средний перевод: *{avg:,} ₽*\n"
        )
        if db["transactions"]:
            last = db["transactions"][-1]
            text += f"\n🕐 *Последний перевод:*\n└ _{last['amount']:,} ₽ — {last['date']}_\n"
        if top_users:
            text += f"\n🏆 *Топ отправителей:*\n"
            medals = ["🥇","🥈","🥉"]
            for i,(uid,u) in enumerate(top_users):
                text += f"{medals[i]} ID `{uid}` — *{u['total_sent']:,} ₽*\n"
        await query.edit_message_text(text, reply_markup=back_kb(), parse_mode="Markdown")
        return MAIN_MENU

    # ── CONFIRM PAYMENT ───────────────────────
    elif data == "confirm_pay":
        idx = ctx.user_data.get("selected_card_idx")
        amount = ctx.user_data.get("amount")
        if idx is None or amount is None:
            await query.edit_message_text("❌ Ошибка. Начните заново.", reply_markup=back_kb())
            return MAIN_MENU

        card = db["cards"][idx]
        user = get_user(db, user_id)
        user["total_sent"] += amount
        user["transactions_count"] += 1

        tx = {
            "user_id": user_id,
            "user_name": query.from_user.first_name,
            "card_name": card["name"],
            "card_number": card["number"],
            "amount": amount,
            "date": datetime.now().strftime("%d.%m.%Y %H:%M")
        }
        db["transactions"].append(tx)
        save_data(db)
        ctx.user_data.clear()

        await query.edit_message_text(
            f"✅ *Перевод оформлен!*\n"
            f"────────────────\n"
            f"💳 Карта: *{card['name']}*\n"
            f"🔢 Номер: `{card['number']}`\n"
            f"🏦 Банк: {card.get('bank', '—')}\n"
            f"👤 Владелец: {card.get('owner', '—')}\n"
            f"💰 Сумма: *{amount:,} ₽*\n\n"
            f"📌 Пожалуйста, выполните перевод вручную\nпо указанным реквизитам.",
            reply_markup=back_kb(),
            parse_mode="Markdown"
        )
        return MAIN_MENU

    elif data == "cancel_pay":
        ctx.user_data.clear()
        await query.edit_message_text(
            "❌ Перевод отменён.",
            reply_markup=back_kb(),
            parse_mode="Markdown"
        )
        return MAIN_MENU

    # ── ADMIN PANEL ───────────────────────────
    elif data == "admin_panel":
        if user_id not in ADMIN_IDS:
            await query.answer("⛔ Нет доступа", show_alert=True)
            return MAIN_MENU
        await query.edit_message_text(
            "⚙️ *Админ-панель*\n────────────────",
            reply_markup=admin_menu_kb(),
            parse_mode="Markdown"
        )
        return ADMIN_MENU

    elif data == "admin_list":
        if not db["cards"]:
            await query.edit_message_text("📋 *Карт нет.*", reply_markup=back_kb("admin_panel"), parse_mode="Markdown")
            return ADMIN_MENU
        text = "📋 *Список карт:*\n────────────────\n"
        for i, c in enumerate(db["cards"]):
            text += f"\n*{i+1}. {c['name']}*\n`{c['number']}`\n{c.get('bank','—')} | {c.get('owner','—')}\n"
        await query.edit_message_text(text, reply_markup=back_kb("admin_panel"), parse_mode="Markdown")
        return ADMIN_MENU

    elif data == "admin_add":
        ctx.user_data["admin_action"] = "add"
        await query.edit_message_text(
            "➕ *Добавление карты*\n\n"
            "Отправьте данные в формате:\n"
            "`Название|Номер карты|Банк|Владелец`\n\n"
            "Пример:\n`Основная|4276 1234 5678 9012|Сбербанк|Иван Иванов`",
            reply_markup=back_kb("admin_panel"),
            parse_mode="Markdown"
        )
        return ADMIN_ADD_CARD

    elif data == "admin_edit":
        if not db["cards"]:
            await query.answer("Карт нет!", show_alert=True)
            return ADMIN_MENU
        ctx.user_data["admin_action"] = "edit"
        buttons = []
        for i, c in enumerate(db["cards"]):
            buttons.append([InlineKeyboardButton(f"✏️ {c['name']} — ...{c['number'][-4:]}", callback_data=f"edit_card_{i}")])
        buttons.append([InlineKeyboardButton("◀️ Назад", callback_data="admin_panel")])
        await query.edit_message_text(
            "✏️ *Выберите карту для редактирования:*",
            reply_markup=InlineKeyboardMarkup(buttons),
            parse_mode="Markdown"
        )
        return ADMIN_EDIT_CARD

    elif data.startswith("edit_card_"):
        idx = int(data.split("_")[2])
        ctx.user_data["edit_card_idx"] = idx
        card = db["cards"][idx]
        await query.edit_message_text(
            f"✏️ Редактирование карты *{card['name']}*\n\n"
            f"Текущие данные:\n{fmt_card(card)}\n\n"
            f"Отправьте новые данные в формате:\n"
            f"`Название|Номер карты|Банк|Владелец`",
            reply_markup=back_kb("admin_panel"),
            parse_mode="Markdown"
        )
        return ADMIN_EDIT_CARD

    elif data == "admin_delete":
        if not db["cards"]:
            await query.answer("Карт нет!", show_alert=True)
            return ADMIN_MENU
        buttons = []
        for i, c in enumerate(db["cards"]):
            buttons.append([InlineKeyboardButton(f"🗑 {c['name']} — ...{c['number'][-4:]}", callback_data=f"del_card_{i}")])
        buttons.append([InlineKeyboardButton("◀️ Назад", callback_data="admin_panel")])
        await query.edit_message_text(
            "🗑 *Выберите карту для удаления:*",
            reply_markup=InlineKeyboardMarkup(buttons),
            parse_mode="Markdown"
        )
        return ADMIN_DELETE_CARD

    elif data.startswith("del_card_"):
        idx = int(data.split("_")[2])
        removed = db["cards"].pop(idx)
        save_data(db)
        await query.edit_message_text(
            f"✅ Карта *{removed['name']}* удалена.",
            reply_markup=back_kb("admin_panel"),
            parse_mode="Markdown"
        )
        return ADMIN_MENU

    elif data == "admin_stats":
        total = sum(t["amount"] for t in db["transactions"])
        count = len(db["transactions"])
        users_count = len(db["users"])

        top_users = sorted(
            db["users"].items(),
            key=lambda x: x[1]["total_sent"],
            reverse=True
        )[:5]

        text = (
            f"📊 *Полная статистика*\n"
            f"────────────────\n"
            f"👥 Пользователей: *{users_count}*\n"
            f"🔢 Переводов: *{count}*\n"
            f"💰 Итого: *{total:,} ₽*\n\n"
            f"🏆 *Топ пользователей:*\n"
        )
        for uid, u in top_users:
            text += f"  • ID `{uid}` — {u['total_sent']:,} ₽ ({u['transactions_count']} пер.)\n"

        if db["transactions"]:
            text += f"\n📝 *Последние переводы:*\n"
            for t in db["transactions"][-5:][::-1]:
                text += f"  • {t['user_name']} → {t['card_name']}: *{t['amount']:,} ₽* ({t['date']})\n"

        await query.edit_message_text(text, reply_markup=back_kb("admin_panel"), parse_mode="Markdown")
        return ADMIN_MENU

    return MAIN_MENU


async def text_handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    state = ctx.user_data.get("state_override")
    db = load_data()
    user_id = update.effective_user.id
    text = update.message.text.strip()

    # Determine current FSM state from context
    # We'll use user_data to track sub-states
    admin_action = ctx.user_data.get("admin_action")
    edit_card_idx = ctx.user_data.get("edit_card_idx")
    selected_card_idx = ctx.user_data.get("selected_card_idx")

    # ── ENTER AMOUNT ──────────────────────────
    if selected_card_idx is not None and "amount" not in ctx.user_data:
        try:
            amount = float(text.replace(",", ".").replace(" ", ""))
            if amount <= 0:
                raise ValueError
        except ValueError:
            await update.message.reply_text(
                "❌ Введите корректную сумму (число больше 0):",
                reply_markup=back_kb("send_money")
            )
            return ENTER_AMOUNT

        ctx.user_data["amount"] = amount
        card = db["cards"][selected_card_idx]
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ Подтвердить", callback_data="confirm_pay"),
             InlineKeyboardButton("❌ Отмена", callback_data="cancel_pay")]
        ])
        await update.message.reply_text(
            f"📋 *Подтверждение перевода*\n"
            f"────────────────\n"
            f"{fmt_card(card)}\n\n"
            f"💰 Сумма: *{amount:,.2f} ₽*\n\n"
            f"Подтвердите перевод:",
            reply_markup=kb,
            parse_mode="Markdown"
        )
        return CONFIRM_PAYMENT

    # ── ADMIN ADD CARD ────────────────────────
    elif admin_action == "add" and user_id in ADMIN_IDS:
        parts = [p.strip() for p in text.split("|")]
        if len(parts) < 2:
            await update.message.reply_text(
                "❌ Неверный формат. Используйте:\n`Название|Номер|Банк|Владелец`",
                parse_mode="Markdown"
            )
            return ADMIN_ADD_CARD

        card = {
            "name": parts[0],
            "number": parts[1],
            "bank": parts[2] if len(parts) > 2 else "",
            "owner": parts[3] if len(parts) > 3 else ""
        }
        db["cards"].append(card)
        save_data(db)
        ctx.user_data.pop("admin_action", None)
        await update.message.reply_text(
            f"✅ *Карта добавлена!*\n\n{fmt_card(card)}",
            reply_markup=back_kb("admin_panel"),
            parse_mode="Markdown"
        )
        return ADMIN_MENU

    # ── ADMIN EDIT CARD ───────────────────────
    elif edit_card_idx is not None and user_id in ADMIN_IDS:
        parts = [p.strip() for p in text.split("|")]
        if len(parts) < 2:
            await update.message.reply_text(
                "❌ Неверный формат. Используйте:\n`Название|Номер|Банк|Владелец`",
                parse_mode="Markdown"
            )
            return ADMIN_EDIT_CARD

        db["cards"][edit_card_idx] = {
            "name": parts[0],
            "number": parts[1],
            "bank": parts[2] if len(parts) > 2 else "",
            "owner": parts[3] if len(parts) > 3 else ""
        }
        save_data(db)
        ctx.user_data.pop("edit_card_idx", None)
        ctx.user_data.pop("admin_action", None)
        await update.message.reply_text(
            f"✅ *Карта обновлена!*\n\n{fmt_card(db['cards'][edit_card_idx])}",
            reply_markup=back_kb("admin_panel"),
            parse_mode="Markdown"
        )
        return ADMIN_MENU

    else:
        await update.message.reply_text(
            "Используйте /start для открытия меню.",
            reply_markup=back_kb()
        )
        return MAIN_MENU


# ========================
# MAIN
# ========================

def main():
    app = Application.builder().token(BOT_TOKEN).build()

    conv = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            MAIN_MENU: [CallbackQueryHandler(button_handler)],
            SELECT_CARD: [CallbackQueryHandler(button_handler)],
            ENTER_AMOUNT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler),
                CallbackQueryHandler(button_handler)
            ],
            CONFIRM_PAYMENT: [CallbackQueryHandler(button_handler)],
            ADMIN_MENU: [CallbackQueryHandler(button_handler)],
            ADMIN_ADD_CARD: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler),
                CallbackQueryHandler(button_handler)
            ],
            ADMIN_EDIT_CARD: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler),
                CallbackQueryHandler(button_handler)
            ],
            ADMIN_DELETE_CARD: [CallbackQueryHandler(button_handler)],
        },
        fallbacks=[CommandHandler("start", start)],
        per_message=False
    )

    app.add_handler(conv)
    print("🤖 Бот запущен!")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
