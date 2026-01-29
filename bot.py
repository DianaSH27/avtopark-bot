"""
Telegram Bot для автопарку з Mini App
Оптимізований для безкоштовного хостингу на Render.com
Парсить повідомлення з каналу та надає дані через Web App
"""

import os
import json
import re
from datetime import datetime
from telegram import Update, WebAppInfo, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

# ===== КОНФІГУРАЦІЯ З ЗМІННИХ ОТОЧЕННЯ =====
# Для Render.com, Railway, Heroku та інших хостингів
BOT_TOKEN = os.environ.get('BOT_TOKEN') or os.environ.get('TELEGRAM_BOT_TOKEN')
CHANNEL_ID = os.environ.get('CHANNEL_ID') or os.environ.get('TELEGRAM_CHANNEL_ID')
WEB_APP_URL = os.environ.get('WEB_APP_URL')

# Fallback для локальної розробки (якщо змінні оточення не задані)
if not BOT_TOKEN:
    BOT_TOKEN = "YOUR_BOT_TOKEN_HERE"  # Для локального тестування
if not CHANNEL_ID:
    CHANNEL_ID = "@your_channel_id"     # Для локального тестування
if not WEB_APP_URL:
    WEB_APP_URL = "https://your-username.github.io/autopark-miniapp/"

# Перевірка наявності обов'язкових змінних
if BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
    print("⚠️  УВАГА: BOT_TOKEN не налаштований!")
    print("📝 Налаштуйте змінні оточення:")
    print("   export BOT_TOKEN='ваш_токен'")
    print("   export CHANNEL_ID='ваш_канал'")
    print("   export WEB_APP_URL='ваш_url'")

# ===== БАЗА ДАНИХ (в пам'яті) =====
# В production використовуйте Redis, PostgreSQL або MongoDB
cars_database = []


def parse_car_from_message(message_text: str, photos: list) -> dict:
    """
    Парсить повідомлення з каналу та витягує дані про автомобіль
    
    Очікуваний формат повідомлення:
    Toyota Camry 2019
    📍 Запоріжжя
    💰 $28,000
    🏃 85,000 км
    ⚡ Бензин
    ⚙️ Автомат
    🎨 Чорний
    
    Опис авто...
    """
    
    car_data = {
        "id": len(cars_database) + 1,
        "timestamp": datetime.now().isoformat(),
        "images": photos
    }
    
    lines = message_text.strip().split('\n')
    
    # Перша строка - марка, модель, рік
    first_line = lines[0] if lines else ""
    match = re.search(r'(.+?)\s+(\d{4})', first_line)
    if match:
        brand_model = match.group(1).strip()
        parts = brand_model.split()
        car_data["brand"] = parts[0] if parts else "Невідомо"
        car_data["model"] = " ".join(parts[1:]) if len(parts) > 1 else "Невідомо"
        car_data["year"] = int(match.group(2))
    
    # Парсимо інші параметри
    for line in lines[1:]:
        line = line.strip()
        
        # Місто
        if '📍' in line:
            car_data["city"] = line.replace('📍', '').strip()
        
        # Ціна
        elif '💰' in line:
            price_str = re.sub(r'[^\d]', '', line)
            car_data["price"] = int(price_str) if price_str else 0
        
        # Пробіг
        elif '🏃' in line:
            mileage_str = re.sub(r'[^\d]', '', line)
            car_data["mileage"] = int(mileage_str) if mileage_str else 0
        
        # Паливо
        elif '⚡' in line:
            car_data["fuel"] = line.replace('⚡', '').strip()
        
        # КПП
        elif '⚙️' in line:
            car_data["transmission"] = line.replace('⚙️', '').strip()
        
        # Колір
        elif '🎨' in line:
            car_data["color"] = line.replace('🎨', '').strip()
        
        # Опис (все що після основних параметрів)
        elif line and not any(emoji in line for emoji in ['📍', '💰', '🏃', '⚡', '⚙️', '🎨']):
            if "description" not in car_data:
                car_data["description"] = line
            else:
                car_data["description"] += " " + line
    
    # Встановлюємо значення за замовчуванням
    car_data.setdefault("brand", "Невідомо")
    car_data.setdefault("model", "Невідомо")
    car_data.setdefault("year", 2020)
    car_data.setdefault("city", "Запоріжжя")
    car_data.setdefault("price", 0)
    car_data.setdefault("mileage", 0)
    car_data.setdefault("fuel", "Бензин")
    car_data.setdefault("transmission", "Автомат")
    car_data.setdefault("color", "Невідомо")
    car_data.setdefault("description", "Опис відсутній")
    car_data.setdefault("phone", "+380501234567")  # Ваш контактний номер
    
    return car_data


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда /start - показує головне меню"""
    
    keyboard = [
        [InlineKeyboardButton(
            "🚗 Переглянути автомобілі", 
            web_app=WebAppInfo(url=WEB_APP_URL)
        )],
        [InlineKeyboardButton("📊 Статистика", callback_data="stats")],
        [InlineKeyboardButton("ℹ️ Про нас", callback_data="about")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    welcome_text = f"""
🚗 <b>Вітаємо в Автопарку!</b>

Тут ви можете переглянути всі наші автомобілі в наявності.

📍 <b>Міста:</b> Запоріжжя, Дніпро
💰 <b>Ціни:</b> Актуальні та договірні
📸 <b>Фото:</b> Реальні знімки авто
📞 <b>Контакт:</b> Прямий зв'язок з менеджером

<i>Натисніть кнопку нижче, щоб переглянути каталог!</i>
    """
    
    await update.message.reply_text(
        welcome_text,
        parse_mode='HTML',
        reply_markup=reply_markup
    )


async def handle_channel_post(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обробляє пости з каналу та додає автомобілі до БД"""
    
    message = update.channel_post
    if not message:
        return
    
    # Отримуємо текст та фото
    text = message.text or message.caption or ""
    photos = []
    
    if message.photo:
        # Беремо найбільше фото
        largest_photo = max(message.photo, key=lambda p: p.width * p.height)
        photo_file = await largest_photo.get_file()
        photos.append(photo_file.file_path)
    
    # Парсимо авто
    if text:
        car_data = parse_car_from_message(text, photos)
        cars_database.append(car_data)
        
        print(f"✅ Додано автомобіль: {car_data['brand']} {car_data['model']} {car_data['year']}")
        print(f"📊 Всього автомобілів в базі: {len(cars_database)}")


async def get_cars(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда для отримання списку автомобілів (для Web App)"""
    
    city_filter = context.args[0] if context.args else None
    
    filtered_cars = cars_database
    if city_filter and city_filter != "all":
        filtered_cars = [car for car in cars_database if car.get("city") == city_filter]
    
    response = {
        "total": len(cars_database),
        "filtered": len(filtered_cars),
        "cars": filtered_cars
    }
    
    await update.message.reply_text(
        json.dumps(response, ensure_ascii=False, indent=2),
        parse_mode='HTML'
    )


async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показує статистику автомобілів"""
    
    total = len(cars_database)
    
    cities = {}
    for car in cars_database:
        city = car.get("city", "Невідомо")
        cities[city] = cities.get(city, 0) + 1
    
    stats_text = f"""
📊 <b>Статистика автопарку</b>

🚗 <b>Всього автомобілів:</b> {total}

📍 <b>По містах:</b>
"""
    
    for city, count in cities.items():
        stats_text += f"  • {city}: {count} авто\n"
    
    if total > 0:
        avg_price = sum(car.get("price", 0) for car in cars_database) / total
        stats_text += f"\n💰 <b>Середня ціна:</b> ${avg_price:,.0f}"
    
    await update.message.reply_text(stats_text, parse_mode='HTML')


async def add_car_manually(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Додати автомобіль вручну
    Використання: /add_car Toyota Camry 2019 | Запоріжжя | 28000 | ...
    """
    
    if not context.args:
        await update.message.reply_text(
            "❌ Використання: /add_car <дані через |>\n\n"
            "Приклад:\n"
            "/add_car Toyota Camry 2019 | Запоріжжя | 28000 | 85000 | Бензин | Автомат | Чорний | Опис авто"
        )
        return
    
    # Парсимо дані
    data_str = " ".join(context.args)
    parts = [p.strip() for p in data_str.split("|")]
    
    if len(parts) < 7:
        await update.message.reply_text("❌ Недостатньо даних. Перевірте формат команди.")
        return
    
    try:
        brand_model_year = parts[0].split()
        car_data = {
            "id": len(cars_database) + 1,
            "brand": brand_model_year[0],
            "model": " ".join(brand_model_year[1:-1]),
            "year": int(brand_model_year[-1]),
            "city": parts[1],
            "price": int(parts[2]),
            "mileage": int(parts[3]),
            "fuel": parts[4],
            "transmission": parts[5],
            "color": parts[6],
            "description": parts[7] if len(parts) > 7 else "Опис відсутній",
            "phone": "+380501234567",
            "images": [],
            "timestamp": datetime.now().isoformat()
        }
        
        cars_database.append(car_data)
        
        await update.message.reply_text(
            f"✅ Автомобіль додано!\n\n"
            f"🚗 {car_data['brand']} {car_data['model']} {car_data['year']}\n"
            f"📍 {car_data['city']}\n"
            f"💰 ${car_data['price']:,}"
        )
        
    except Exception as e:
        await update.message.reply_text(f"❌ Помилка: {str(e)}")


async def health_check(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Перевірка працездатності бота"""
    
    status_text = f"""
✅ <b>Бот працює!</b>

📊 <b>Статистика:</b>
• Автомобілів в базі: {len(cars_database)}
• Web App URL: {WEB_APP_URL[:50]}...
• Канал: {CHANNEL_ID}

⚡ <b>Статус:</b> Online
🕐 <b>Час:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
    """
    
    await update.message.reply_text(status_text, parse_mode='HTML')


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обробка помилок"""
    print(f"❌ Помилка: {context.error}")


def main():
    """Запуск бота"""
    
    print("=" * 50)
    print("🤖 Запуск бота автопарку...")
    print("=" * 50)
    
    # Перевірка налаштувань
    if BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
        print("❌ КРИТИЧНА ПОМИЛКА: BOT_TOKEN не налаштований!")
        print("\n📝 Налаштуйте змінні оточення:")
        print("   • BOT_TOKEN - токен бота з @BotFather")
        print("   • CHANNEL_ID - ID вашого Telegram каналу")
        print("   • WEB_APP_URL - URL вашого Mini App")
        print("\nДля Render.com:")
        print("   Dashboard → Environment → Add Environment Variable")
        return
    
    print(f"✅ BOT_TOKEN: {BOT_TOKEN[:10]}***")
    print(f"✅ CHANNEL_ID: {CHANNEL_ID}")
    print(f"✅ WEB_APP_URL: {WEB_APP_URL}")
    print()
    
    # Створюємо додаток
    application = Application.builder().token(BOT_TOKEN).build()
    
    # Додаємо обробники команд
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("get_cars", get_cars))
    application.add_handler(CommandHandler("stats", stats))
    application.add_handler(CommandHandler("add_car", add_car_manually))
    application.add_handler(CommandHandler("health", health_check))
    
    # Обробка постів з каналу
    application.add_handler(MessageHandler(
        filters.ChatType.CHANNEL,
        handle_channel_post
    ))
    
    # Обробник помилок
    application.add_error_handler(error_handler)
    
    print("=" * 50)
    print("✅ Бот запущено успішно!")
    print("=" * 50)
    print(f"📱 Web App URL: {WEB_APP_URL}")
    print(f"📢 Відстежується канал: {CHANNEL_ID}")
    print(f"🔧 Доступні команди:")
    print("   /start - Головне меню")
    print("   /stats - Статистика")
    print("   /get_cars - Список авто")
    print("   /add_car - Додати авто вручну")
    print("   /health - Перевірка стану")
    print("=" * 50)
    print("🔄 Бот працює... (Ctrl+C для зупинки)")
    print()
    
    # Запускаємо бота
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
