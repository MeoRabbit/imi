import json
import os
import asyncio
import random
import logging
from telethon import events

# Минимальное логирование
logging.basicConfig(level=logging.ERROR)
logger = logging.getLogger(__name__)

# --- Оптимизированное хранилище (Минимум ОЗУ) ---
class Storage:
    __slots__ = ['directory', '_cache'] # Экономия памяти на объекте класса
    def __init__(self, directory="imitat/data"):
        self.directory = directory
        if not os.path.exists(directory):
            os.makedirs(directory)
        self._cache = {} 

    def load(self, user_id):
        # Кэшируем только активных пользователей
        if user_id in self._cache:
            return self._cache[user_id]
        
        path = os.path.join(self.directory, f"{user_id}.json")
        if not os.path.exists(path):
            return {}
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                self._cache[user_id] = data
                return data
        except:
            return {}

    def save(self, user_id, data):
        self._cache[user_id] = data
        path = os.path.join(self.directory, f"{user_id}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)

# --- Главный код Имитатора ---
class Imitator:
    __slots__ = ['client', 'storage', 'active_tasks', 'modes']
    def __init__(self, client):
        self.client = client
        self.storage = Storage()
        self.active_tasks = {} 
        self.modes = ("typing", "voice", "video", "photo", "document", "round") # Tuple вместо List (быстрее и легче)

    async def _imit_loop(self, chat_id, mode):
        while True:
            try:
                # Прямая отправка действия без лишних объектов
                await self.client.send_chat_action(chat_id, mode if mode != "mixed" else random.choice(self.modes))
                await asyncio.sleep(4.7) # Оптимальный интервал для Telegram API
            except asyncio.CancelledError:
                break
            except:
                await asyncio.sleep(60) # При ошибке ждем дольше, чтобы не спамить

    async def start(self, user_id, chat_id, mode="typing"):
        try:
            # Парсинг цели
            if isinstance(chat_id, str) and not chat_id.lstrip('-').isdigit():
                entity = await self.client.get_entity(chat_id)
                chat_id = entity.id
            else:
                chat_id = int(chat_id)
        except:
            return False

        task_key = (user_id, chat_id)
        if task_key in self.active_tasks:
            self.active_tasks[task_key].cancel()
        
        self.active_tasks[task_key] = asyncio.create_task(self._imit_loop(chat_id, mode))
        
        data = self.storage.load(user_id)
        data[str(chat_id)] = mode
        self.storage.save(user_id, data)
        return True

    def stop(self, user_id, chat_id):
        try: chat_id = int(chat_id)
        except: pass
        
        task_key = (user_id, chat_id)
        if task_key in self.active_tasks:
            self.active_tasks[task_key].cancel()
            del self.active_tasks[task_key]
        
        data = self.storage.load(user_id)
        if str(chat_id) in data:
            del data[str(chat_id)]
            self.storage.save(user_id, data)

    async def handle_command(self, event):
        user_id = (await event.client.get_me()).id
        raw = event.raw_text.strip()
        if not raw.startswith("."): return
        
        parts = raw[1:].split()
        if not parts: return
        cmd = parts[0].lower()

        try:
            if cmd == "ih":
                await event.edit("<b>.i [режим] [id/@]\n.is [id/@]\n.isa</b>", parse_mode="html")
            elif cmd == "isa":
                # Остановить всё
                for (uid, cid), task in list(self.active_tasks.items()):
                    if uid == user_id:
                        task.cancel()
                        del self.active_tasks[(uid, cid)]
                self.storage.save(user_id, {})
                await event.edit("🔴")
            elif cmd == "is":
                target = parts[1] if len(parts) > 1 else event.chat_id
                # Если это username, найдем ID
                if isinstance(target, str) and not target.lstrip('-').isdigit():
                    try: target = (await self.client.get_entity(target)).id
                    except: pass
                self.stop(user_id, target)
                await event.edit("🔴")
            elif cmd == "i":
                if len(parts) < 2: return
                mode = parts[1].lower()
                target = parts[2] if len(parts) > 2 else event.chat_id
                if await self.start(user_id, target, mode):
                    await event.edit("🟢")
                else:
                    await event.edit("⚫")
        except:
            await event.edit("⚫")