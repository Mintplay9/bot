"""
Telegram 多功能机器人
功能1：双向客服 - 用户消息转发给管理员，管理员回复转发给用户
功能2：自动发卡 - 商品展示、下单、人工确认发货
"""

import os
import json
import random
import re
import time
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes

# ============ 配置区域 ============
BOT_TOKEN = os.environ.get("BOT_TOKEN", "7688941042:AAEvCryt-dKH5E-6NFix5Eixo8xaAfFcBUM")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "1483582101"))
# =================================

# 数据文件
PRODUCTS_FILE = "products.json"
ORDERS_FILE = "orders.json"
CARDS_FILE = "cards.json"
SESSIONS_FILE = "sessions.json"
PAYMENT_QR = "payment_qr.jpg"

# 消息ID到用户ID的映射（用于双向客服）
message_to_user = {}

def load_json(file):
    if os.path.exists(file):
        with open(file, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def save_json(file, data):
    with open(file, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def init_data():
    """初始化示例数据"""
    if not os.path.exists(PRODUCTS_FILE):
        products = {
            "1": {"name": "商品A", "price": 10, "desc": "这是商品A的描述"},
            "2": {"name": "商品B", "price": 20, "desc": "这是商品B的描述"},
            "3": {"name": "商品C", "price": 50, "desc": "这是商品C的描述"}
        }
        save_json(PRODUCTS_FILE, products)
    
    if not os.path.exists(CARDS_FILE):
        cards = {
            "1": ["卡密A-001", "卡密A-002", "卡密A-003"],
            "2": ["卡密B-001", "卡密B-002"],
            "3": ["卡密C-001"]
        }
        save_json(CARDS_FILE, cards)
    
    if not os.path.exists(ORDERS_FILE):
        save_json(ORDERS_FILE, {})
    
    if not os.path.exists(SESSIONS_FILE):
        save_json(SESSIONS_FILE, {})

def generate_order_amount(base_price):
    """返回固定金额"""
    return base_price

def generate_order_id():
    """生成订单号"""
    return f"{int(time.time())}{random.randint(100, 999)}"

# ============ 通用命令 ============

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """开始命令"""
    user = update.effective_user
    
    if user.id == ADMIN_ID:
        await update.message.reply_text(
            "👋 管理员你好！\n\n"
            "【发卡管理】\n"
            "/orders - 查看待处理订单\n"
            "/stock - 查看库存\n"
            "/addcard <商品ID> <卡密> - 添加卡密\n"
            "/addproduct <名称> <价格> <描述> - 添加商品\n"
            "发送图片 - 设置收款码\n\n"
            "【客服功能】\n"
            "/list - 查看所有用户\n"
            "/broadcast <消息> - 群发消息\n"
            "/send <用户ID> <消息> - 发给指定用户\n"
            "回复转发的消息 - 回复该用户"
        )
    else:
        # 保存用户信息
        sessions = load_json(SESSIONS_FILE)
        sessions[str(user.id)] = {
            "username": user.username or "",
            "first_name": user.first_name or "",
            "last_name": user.last_name or ""
        }
        save_json(SESSIONS_FILE, sessions)
        
        await update.message.reply_text(
            f"👋 欢迎 {user.first_name}！\n\n"
            "请选择功能：",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🛒 购买商品", callback_data="show_products")],
                [InlineKeyboardButton("📋 我的订单", callback_data="my_orders")],
                [InlineKeyboardButton("💬 联系客服", callback_data="contact_support")]
            ])
        )


# ============ 发卡功能 ============

async def show_products(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """显示商品列表"""
    query = update.callback_query
    await query.answer()
    
    products = load_json(PRODUCTS_FILE)
    cards = load_json(CARDS_FILE)
    
    if not products:
        await query.edit_message_text("暂无商品")
        return
    
    text = "🛍 商品列表：\n\n"
    buttons = []
    
    for pid, product in products.items():
        stock = len(cards.get(pid, []))
        text += f"📦 {product['name']}\n"
        text += f"   💰 价格：{product['price']} 元\n"
        text += f"   📝 {product['desc']}\n"
        text += f"   📊 库存：{stock}\n\n"
        buttons.append([InlineKeyboardButton(
            f"购买 {product['name']} - ¥{product['price']}", 
            callback_data=f"buy_{pid}"
        )])
    
    buttons.append([InlineKeyboardButton("🔙 返回", callback_data="back_home")])
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(buttons))

async def buy_product(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """购买商品 - 选择数量"""
    query = update.callback_query
    await query.answer()
    
    pid = query.data.split("_")[1]
    products = load_json(PRODUCTS_FILE)
    cards = load_json(CARDS_FILE)
    
    if pid not in products:
        await query.edit_message_text("商品不存在")
        return
    
    product = products[pid]
    stock = len(cards.get(pid, []))
    
    if stock == 0:
        await query.edit_message_text(
            "❌ 该商品已售罄",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 返回商品列表", callback_data="show_products")]
            ])
        )
        return
    
    # 显示数量选择
    text = f"📦 {product['name']}\n"
    text += f"💰 单价：{product['price']} 元\n"
    text += f"📊 库存：{stock}\n\n"
    text += f"请选择购买数量："
    
    # 生成数量按钮（最多显示到库存数量，最多10个）
    max_qty = min(stock, 10)
    buttons = []
    row = []
    for i in range(1, max_qty + 1):
        row.append(InlineKeyboardButton(str(i), callback_data=f"qty_{pid}_{i}"))
        if len(row) == 5:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    
    buttons.append([InlineKeyboardButton("🔙 返回", callback_data="show_products")])
    
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(buttons))

async def confirm_quantity(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """确认数量并创建订单"""
    query = update.callback_query
    await query.answer()
    
    parts = query.data.split("_")
    pid = parts[1]
    qty = int(parts[2])
    
    products = load_json(PRODUCTS_FILE)
    cards = load_json(CARDS_FILE)
    
    if pid not in products:
        await query.edit_message_text("商品不存在")
        return
    
    product = products[pid]
    stock = len(cards.get(pid, []))
    
    if stock < qty:
        await query.edit_message_text(
            f"❌ 库存不足，当前库存：{stock}",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 返回", callback_data=f"buy_{pid}")]
            ])
        )
        return
    
    # 生成订单
    order_id = generate_order_id()
    total_amount = product['price'] * qty
    
    orders = load_json(ORDERS_FILE)
    orders[order_id] = {
        "user_id": query.from_user.id,
        "username": query.from_user.username or "",
        "first_name": query.from_user.first_name or "",
        "product_id": pid,
        "product_name": product['name'],
        "quantity": qty,
        "unit_price": product['price'],
        "amount": total_amount,
        "status": "pending",
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    save_json(ORDERS_FILE, orders)
    
    text = f"📝 订单已创建！\n\n"
    text += f"订单号：`{order_id}`\n"
    text += f"商品：{product['name']}\n"
    text += f"数量：{qty}\n"
    text += f"单价：{product['price']} 元\n"
    text += f"💰 总金额：**{total_amount:.2f} 元**\n\n"
    text += f"支付后点击「已支付」按钮"
    
    if os.path.exists(PAYMENT_QR):
        await query.message.reply_photo(
            photo=open(PAYMENT_QR, 'rb'),
            caption=text,
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("✅ 我已支付", callback_data=f"paid_{order_id}")],
                [InlineKeyboardButton("❌ 取消订单", callback_data=f"cancel_{order_id}")]
            ])
        )
        await query.delete_message()
    else:
        await query.edit_message_text(
            text + "\n\n⚠️ 收款码未设置，请联系管理员",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("✅ 我已支付", callback_data=f"paid_{order_id}")],
                [InlineKeyboardButton("❌ 取消订单", callback_data=f"cancel_{order_id}")]
            ])
        )

async def user_paid(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """用户点击已支付"""
    query = update.callback_query
    await query.answer()
    
    order_id = query.data.split("_")[1]
    orders = load_json(ORDERS_FILE)
    
    if order_id not in orders:
        await query.edit_message_caption("订单不存在")
        return
    
    order = orders[order_id]
    if order['status'] != 'pending':
        await query.answer("订单状态已变更", show_alert=True)
        return
    
    order['status'] = 'paid'
    save_json(ORDERS_FILE, orders)
    
    # 通知管理员
    admin_text = f"💰 新订单待确认！\n\n"
    admin_text += f"订单号：`{order_id}`\n"
    admin_text += f"用户：{order['first_name']}"
    if order['username']:
        admin_text += f" (@{order['username']})"
    admin_text += f"\n用户ID：`{order['user_id']}`\n"
    admin_text += f"商品：{order['product_name']}\n"
    admin_text += f"金额：**{order['amount']:.2f} 元**\n"
    admin_text += f"时间：{order['created_at']}"
    
    await context.bot.send_message(
        chat_id=ADMIN_ID,
        text=admin_text,
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ 确认发货", callback_data=f"deliver_{order_id}")],
            [InlineKeyboardButton("❌ 拒绝订单", callback_data=f"reject_{order_id}")]
        ])
    )
    
    try:
        await query.edit_message_caption(
            f"✅ 已通知管理员，请等待确认发货\n\n订单号：{order_id}\n金额：{order['amount']:.2f} 元"
        )
    except:
        await query.message.reply_text(f"✅ 已通知管理员，请等待确认发货\n\n订单号：{order_id}")

async def cancel_order(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """取消订单"""
    query = update.callback_query
    await query.answer()
    
    order_id = query.data.split("_")[1]
    orders = load_json(ORDERS_FILE)
    
    if order_id in orders and orders[order_id]['status'] == 'pending':
        orders[order_id]['status'] = 'cancelled'
        save_json(ORDERS_FILE, orders)
    
    try:
        await query.edit_message_caption("❌ 订单已取消")
    except:
        await query.edit_message_text("❌ 订单已取消")

async def deliver_order(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """管理员确认发货"""
    query = update.callback_query
    
    if query.from_user.id != ADMIN_ID:
        await query.answer("无权限", show_alert=True)
        return
    
    order_id = query.data.split("_")[1]
    orders = load_json(ORDERS_FILE)
    cards = load_json(CARDS_FILE)
    
    if order_id not in orders:
        await query.answer("订单不存在", show_alert=True)
        return
    
    order = orders[order_id]
    pid = order['product_id']
    qty = order.get('quantity', 1)
    
    if pid not in cards or len(cards[pid]) < qty:
        await query.answer(f"库存不足！需要{qty}个，当前{len(cards.get(pid, []))}个", show_alert=True)
        return
    
    # 取出卡密
    delivered_cards = []
    for _ in range(qty):
        delivered_cards.append(cards[pid].pop(0))
    save_json(CARDS_FILE, cards)
    
    order['status'] = 'delivered'
    order['card'] = delivered_cards
    order['delivered_at'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    save_json(ORDERS_FILE, orders)
    
    # 发送卡密给用户
    cards_text = "\n".join([f"`{c}`" for c in delivered_cards])
    user_text = f"🎉 订单已完成！\n\n"
    user_text += f"订单号：`{order_id}`\n"
    user_text += f"商品：{order['product_name']}\n"
    user_text += f"数量：{qty}\n"
    user_text += f"━━━━━━━━━━━━━━\n"
    user_text += f"🔑 您的卡密：\n{cards_text}\n"
    user_text += f"━━━━━━━━━━━━━━\n"
    user_text += f"感谢购买！"
    
    try:
        await context.bot.send_message(chat_id=order['user_id'], text=user_text, parse_mode="Markdown")
        await query.answer("✅ 发货成功")
    except Exception as e:
        await query.answer(f"发送失败: {e}", show_alert=True)
        return
    
    await query.edit_message_text(query.message.text + f"\n\n✅ 已发货\n卡密：{delivered_cards}", parse_mode="Markdown")

async def reject_order(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """管理员拒绝订单"""
    query = update.callback_query
    
    if query.from_user.id != ADMIN_ID:
        await query.answer("无权限", show_alert=True)
        return
    
    order_id = query.data.split("_")[1]
    orders = load_json(ORDERS_FILE)
    
    if order_id not in orders:
        await query.answer("订单不存在", show_alert=True)
        return
    
    order = orders[order_id]
    order['status'] = 'rejected'
    save_json(ORDERS_FILE, orders)
    
    await context.bot.send_message(chat_id=order['user_id'], text=f"❌ 订单被拒绝\n\n订单号：{order_id}\n\n如有疑问请联系客服")
    await query.edit_message_text(query.message.text + "\n\n❌ 已拒绝", parse_mode="Markdown")
    await query.answer("已拒绝")

async def my_orders(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """查看我的订单"""
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    orders = load_json(ORDERS_FILE)
    user_orders = {oid: o for oid, o in orders.items() if o['user_id'] == user_id}
    
    if not user_orders:
        await query.edit_message_text(
            "📋 暂无订单记录",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 返回", callback_data="back_home")]])
        )
        return
    
    status_map = {'pending': '⏳ 待支付', 'paid': '💰 待发货', 'delivered': '✅ 已完成', 'cancelled': '❌ 已取消', 'rejected': '❌ 已拒绝'}
    
    text = "📋 我的订单：\n\n"
    for oid, order in list(user_orders.items())[-10:]:
        text += f"订单：{oid}\n商品：{order['product_name']}\n金额：{order['amount']:.2f} 元\n状态：{status_map.get(order['status'], order['status'])}\n"
        if order.get('card'):
            text += f"卡密：`{order['card']}`\n"
        text += "\n"
    
    await query.edit_message_text(text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 返回", callback_data="back_home")]]))


# ============ 双向客服功能 ============

async def contact_support(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """联系客服"""
    query = update.callback_query
    await query.answer()
    
    context.user_data['mode'] = 'support'
    await query.edit_message_text(
        "💬 客服模式\n\n请直接发送消息，我们会尽快回复您。\n\n发送 /start 返回主菜单"
    )

async def handle_user_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """处理用户发来的消息（客服模式）"""
    user = update.effective_user
    message = update.message
    
    # 保存用户信息
    sessions = load_json(SESSIONS_FILE)
    sessions[str(user.id)] = {
        "username": user.username or "",
        "first_name": user.first_name or "",
        "last_name": user.last_name or ""
    }
    save_json(SESSIONS_FILE, sessions)
    
    # 构建转发给管理员的消息
    user_info = f"👤 用户: {user.first_name}"
    if user.username:
        user_info += f" (@{user.username})"
    user_info += f"\n🆔 ID: {user.id}\n{'─' * 20}\n"
    
    # 转发消息给管理员
    if message.text:
        forwarded = await context.bot.send_message(chat_id=ADMIN_ID, text=f"{user_info}{message.text}")
    elif message.photo:
        forwarded = await context.bot.send_photo(chat_id=ADMIN_ID, photo=message.photo[-1].file_id, caption=f"{user_info}{message.caption or ''}")
    elif message.document:
        forwarded = await context.bot.send_document(chat_id=ADMIN_ID, document=message.document.file_id, caption=f"{user_info}{message.caption or ''}")
    elif message.voice:
        forwarded = await context.bot.send_voice(chat_id=ADMIN_ID, voice=message.voice.file_id, caption=user_info)
    elif message.video:
        forwarded = await context.bot.send_video(chat_id=ADMIN_ID, video=message.video.file_id, caption=f"{user_info}{message.caption or ''}")
    elif message.sticker:
        await context.bot.send_message(chat_id=ADMIN_ID, text=user_info)
        forwarded = await context.bot.send_sticker(chat_id=ADMIN_ID, sticker=message.sticker.file_id)
    else:
        forwarded = await context.bot.send_message(chat_id=ADMIN_ID, text=f"{user_info}[不支持的消息类型]")
    
    message_to_user[forwarded.message_id] = user.id
    await message.reply_text("✅ 消息已发送，请等待回复。")

async def handle_admin_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """处理管理员的回复"""
    message = update.message
    
    if not message.reply_to_message:
        await message.reply_text("⚠️ 请回复用户的消息来进行回复")
        return
    
    original_msg_id = message.reply_to_message.message_id
    user_id = message_to_user.get(original_msg_id)
    
    if not user_id:
        text = message.reply_to_message.text or message.reply_to_message.caption or ""
        match = re.search(r'🆔 ID: (\d+)', text)
        if match:
            user_id = int(match.group(1))
        else:
            await message.reply_text("⚠️ 无法找到该用户，请确保回复的是用户消息")
            return
    
    try:
        if message.text:
            await context.bot.send_message(chat_id=user_id, text=message.text)
        elif message.photo:
            await context.bot.send_photo(chat_id=user_id, photo=message.photo[-1].file_id, caption=message.caption)
        elif message.document:
            await context.bot.send_document(chat_id=user_id, document=message.document.file_id, caption=message.caption)
        elif message.voice:
            await context.bot.send_voice(chat_id=user_id, voice=message.voice.file_id)
        elif message.video:
            await context.bot.send_video(chat_id=user_id, video=message.video.file_id, caption=message.caption)
        elif message.sticker:
            await context.bot.send_sticker(chat_id=user_id, sticker=message.sticker.file_id)
        
        await message.reply_text("✅ 回复已发送")
    except Exception as e:
        await message.reply_text(f"❌ 发送失败: {e}")

# ============ 管理员命令 ============

async def view_orders(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """查看待处理订单"""
    if update.effective_user.id != ADMIN_ID:
        return
    
    orders = load_json(ORDERS_FILE)
    pending = {oid: o for oid, o in orders.items() if o['status'] == 'paid'}
    
    if not pending:
        await update.message.reply_text("✅ 暂无待处理订单")
        return
    
    for oid, order in pending.items():
        text = f"💰 待处理订单\n\n订单号：`{oid}`\n用户：{order['first_name']}"
        if order['username']:
            text += f" (@{order['username']})"
        text += f"\n商品：{order['product_name']}\n金额：**{order['amount']:.2f} 元**\n时间：{order['created_at']}"
        
        await update.message.reply_text(
            text, parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("✅ 确认发货", callback_data=f"deliver_{oid}")],
                [InlineKeyboardButton("❌ 拒绝订单", callback_data=f"reject_{oid}")]
            ])
        )

async def add_card(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """添加卡密"""
    if update.effective_user.id != ADMIN_ID:
        return
    
    if len(context.args) < 2:
        await update.message.reply_text("用法：/addcard <商品ID> <卡密>")
        return
    
    pid = context.args[0]
    card = " ".join(context.args[1:])
    
    products = load_json(PRODUCTS_FILE)
    if pid not in products:
        await update.message.reply_text(f"商品ID {pid} 不存在")
        return
    
    cards = load_json(CARDS_FILE)
    if pid not in cards:
        cards[pid] = []
    cards[pid].append(card)
    save_json(CARDS_FILE, cards)
    
    await update.message.reply_text(f"✅ 卡密已添加\n商品：{products[pid]['name']}\n当前库存：{len(cards[pid])}")

async def batch_add_cards(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """批量添加卡密: /batchcard 商品ID 然后换行输入卡密"""
    if update.effective_user.id != ADMIN_ID:
        return
    
    message = update.message
    text = message.text
    
    # 解析命令和卡密
    lines = text.strip().split('\n')
    if len(lines) < 2:
        await message.reply_text(
            "用法：\n/batchcard <商品ID>\n卡密1\n卡密2\n卡密3\n...\n\n"
            "示例：\n/batchcard 4\nabc123\ndef456\nghi789"
        )
        return
    
    # 第一行获取商品ID
    first_line = lines[0].replace('/batchcard', '').strip()
    if not first_line:
        await message.reply_text("请指定商品ID")
        return
    
    pid = first_line.split()[0]
    
    products = load_json(PRODUCTS_FILE)
    if pid not in products:
        await message.reply_text(f"商品ID {pid} 不存在")
        return
    
    # 剩余行是卡密
    new_cards = [line.strip() for line in lines[1:] if line.strip()]
    
    if not new_cards:
        await message.reply_text("没有检测到卡密")
        return
    
    cards = load_json(CARDS_FILE)
    if pid not in cards:
        cards[pid] = []
    cards[pid].extend(new_cards)
    save_json(CARDS_FILE, cards)
    
    await message.reply_text(
        f"✅ 批量添加成功\n"
        f"商品：{products[pid]['name']}\n"
        f"新增：{len(new_cards)} 个\n"
        f"当前库存：{len(cards[pid])}"
    )

async def add_product(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """添加商品"""
    if update.effective_user.id != ADMIN_ID:
        return
    
    if len(context.args) < 3:
        await update.message.reply_text("用法：/addproduct <名称> <价格> <描述>")
        return
    
    name = context.args[0]
    try:
        price = float(context.args[1])
    except:
        await update.message.reply_text("价格必须是数字")
        return
    desc = " ".join(context.args[2:])
    
    products = load_json(PRODUCTS_FILE)
    pid = str(len(products) + 1)
    products[pid] = {"name": name, "price": price, "desc": desc}
    save_json(PRODUCTS_FILE, products)
    
    cards = load_json(CARDS_FILE)
    cards[pid] = []
    save_json(CARDS_FILE, cards)
    
    await update.message.reply_text(f"✅ 商品已添加\nID：{pid}\n名称：{name}\n价格：{price} 元")

async def del_product(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """删除商品"""
    if update.effective_user.id != ADMIN_ID:
        return
    
    if len(context.args) < 1:
        await update.message.reply_text("用法：/delproduct <商品ID>\n例如：/delproduct 1")
        return
    
    pid = context.args[0]
    products = load_json(PRODUCTS_FILE)
    cards = load_json(CARDS_FILE)
    
    if pid not in products:
        await update.message.reply_text(f"商品ID {pid} 不存在")
        return
    
    name = products[pid]['name']
    del products[pid]
    if pid in cards:
        del cards[pid]
    
    save_json(PRODUCTS_FILE, products)
    save_json(CARDS_FILE, cards)
    
    await update.message.reply_text(f"✅ 已删除商品：{name}")

async def view_stock(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """查看库存"""
    if update.effective_user.id != ADMIN_ID:
        return
    
    products = load_json(PRODUCTS_FILE)
    cards = load_json(CARDS_FILE)
    
    text = "📊 库存情况：\n\n"
    for pid, product in products.items():
        stock = len(cards.get(pid, []))
        text += f"[{pid}] {product['name']} - ¥{product['price']}\n    库存：{stock}\n"
        if stock > 0:
            text += f"    卡密：{cards[pid][:3]}{'...' if stock > 3 else ''}\n"
        text += "\n"
    
    await update.message.reply_text(text)

async def list_users(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """列出所有用户"""
    if update.effective_user.id != ADMIN_ID:
        return
    
    sessions = load_json(SESSIONS_FILE)
    if not sessions:
        await update.message.reply_text("暂无用户记录")
        return
    
    text = "📋 用户列表:\n\n"
    for user_id, info in sessions.items():
        name = info.get("first_name", "未知")
        username = info.get("username", "")
        text += f"• {name}"
        if username:
            text += f" (@{username})"
        text += f" - ID: {user_id}\n"
    
    await update.message.reply_text(text)

async def broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """群发消息"""
    if update.effective_user.id != ADMIN_ID:
        return
    
    if not context.args:
        await update.message.reply_text("用法: /broadcast <消息内容>")
        return
    
    text = " ".join(context.args)
    sessions = load_json(SESSIONS_FILE)
    success, failed = 0, 0
    
    for user_id in sessions.keys():
        try:
            await context.bot.send_message(chat_id=int(user_id), text=text)
            success += 1
        except:
            failed += 1
    
    await update.message.reply_text(f"✅ 群发完成\n成功: {success}\n失败: {failed}")

async def send_to_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """发送消息给指定用户"""
    if update.effective_user.id != ADMIN_ID:
        return
    
    if len(context.args) < 2:
        await update.message.reply_text("用法: /send <用户ID> <消息内容>")
        return
    
    try:
        user_id = int(context.args[0])
        text = " ".join(context.args[1:])
        await context.bot.send_message(chat_id=user_id, text=text)
        await update.message.reply_text("✅ 消息已发送")
    except Exception as e:
        await update.message.reply_text(f"❌ 发送失败: {e}")


async def handle_admin_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """处理管理员发送的图片"""
    message = update.message
    
    # 如果是回复消息，走客服回复逻辑
    if message.reply_to_message:
        await handle_admin_reply(update, context)
        return
    
    # 保存file_id到context，用消息ID作为key
    context.bot_data[f"qr_{message.message_id}"] = message.photo[-1].file_id
    
    # 否则询问是否设置收款码
    await message.reply_text(
        "要将此图片设为收款码吗？",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ 是", callback_data=f"setqr_{message.message_id}")],
            [InlineKeyboardButton("❌ 否", callback_data="cancel_setqr")]
        ])
    )

async def confirm_setqr(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """确认设置收款码"""
    query = update.callback_query
    
    if query.from_user.id != ADMIN_ID:
        return
    
    if query.data == "cancel_setqr":
        await query.edit_message_text("已取消")
        return
    
    # 从bot_data获取file_id
    msg_id = query.data.split("_", 1)[1]
    file_id = context.bot_data.get(f"qr_{msg_id}")
    
    if not file_id:
        await query.edit_message_text("❌ 图片已过期，请重新发送")
        return
    
    file = await context.bot.get_file(file_id)
    await file.download_to_drive(PAYMENT_QR)
    await query.edit_message_text("✅ 收款码已设置")

async def back_home(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """返回主页"""
    query = update.callback_query
    await query.answer()
    
    await query.edit_message_text(
        "请选择功能：",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🛒 购买商品", callback_data="show_products")],
            [InlineKeyboardButton("📋 我的订单", callback_data="my_orders")],
            [InlineKeyboardButton("💬 联系客服", callback_data="contact_support")]
        ])
    )

def main():
    """启动机器人"""
    init_data()
    
    app = Application.builder().token(BOT_TOKEN).build()
    
    # 命令处理
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("orders", view_orders))
    app.add_handler(CommandHandler("addcard", add_card))
    app.add_handler(CommandHandler("batchcard", batch_add_cards))
    app.add_handler(CommandHandler("addproduct", add_product))
    app.add_handler(CommandHandler("stock", view_stock))
    app.add_handler(CommandHandler("list", list_users))
    app.add_handler(CommandHandler("delproduct", del_product))
    app.add_handler(CommandHandler("broadcast", broadcast))
    app.add_handler(CommandHandler("send", send_to_user))
    
    # 回调处理
    app.add_handler(CallbackQueryHandler(show_products, pattern="^show_products$"))
    app.add_handler(CallbackQueryHandler(buy_product, pattern="^buy_"))
    app.add_handler(CallbackQueryHandler(confirm_quantity, pattern="^qty_"))
    app.add_handler(CallbackQueryHandler(user_paid, pattern="^paid_"))
    app.add_handler(CallbackQueryHandler(cancel_order, pattern="^cancel_(?!setqr)"))
    app.add_handler(CallbackQueryHandler(deliver_order, pattern="^deliver_"))
    app.add_handler(CallbackQueryHandler(reject_order, pattern="^reject_"))
    app.add_handler(CallbackQueryHandler(my_orders, pattern="^my_orders$"))
    app.add_handler(CallbackQueryHandler(contact_support, pattern="^contact_support$"))
    app.add_handler(CallbackQueryHandler(back_home, pattern="^back_home$"))
    app.add_handler(CallbackQueryHandler(confirm_setqr, pattern="^setqr_|^cancel_setqr$"))
    
    # 消息处理
    app.add_handler(MessageHandler(filters.PHOTO & filters.User(ADMIN_ID), handle_admin_photo))
    app.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND & filters.User(ADMIN_ID) & filters.REPLY, handle_admin_reply))
    app.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND & ~filters.User(ADMIN_ID), handle_user_message))
    
    print("🤖 多功能机器人启动中...")
    print("功能：发卡系统 + 双向客服")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
