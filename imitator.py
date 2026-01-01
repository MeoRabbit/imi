import asyncio
import random
import logging
from telethon import events
from telethon.errors import (
    ChatWriteForbiddenError, 
    UserNotParticipantError, 
    PeerIdInvalidError, 
    ChannelPrivateError
)
from .. import loader

logger = logging.getLogger(__name__)

@loader.tds
class ImitatorMod(loader.Module):
    """Имитация активности в чате (оптимизированная версия)"""

    strings = {"name": "Imitator"}

    def __init__(self):
        self.config = loader.ModuleConfig(
            loader.ConfigValue("DLY", 5, "Задержка между действиями"),
            loader.ConfigValue("MAX_CHATS", 10, "Макс. кол-во одновременных чатов")
        )
        self._act = {}  # {cid: mode}
        self.MDS = [
            "typing", "voice", "video", "game", "photo",
            "round", "audio", "document", "location", "contact"
        ]

    async def _imt(self, cid, mod):
        """Цикл имитации (без отдельного таска)"""
        while cid in self._act and self._act[cid]: 
            try:
                # Проверяем наличие чата
                entity = await self._client.get_entity(cid)
                
                # Выбираем действие
                act = random.choice(self.MDS) if mod == "mixed" else mod
                
                # Выполняем действие
                async with self._client.action(cid, action=act):
                    await asyncio.sleep(self.config["DLY"])
                    
            except ChatWriteForbiddenError:
                logger.warning(f"Запрет на написание в чате {cid}")
                self._act.pop(cid, None)
                return
                
            except (UserNotParticipantError, PeerIdInvalidError, ChannelPrivateError):
                logger.info(f"Бот не может писать в чат {cid}")
                self._act.pop(cid, None)
                return
                
            except Exception as e:
                logger.error(f"Ошибка имитации в {cid}: {e}")
                await asyncio.sleep(2)

    async def imcmd(self, msg):
        """Запуск имитации. Режимы: typing, voice, video, game, photo, round, audio, document, location, contact, mixed"""
        await msg.delete()
        args = msg.raw_text.split()
        cid = msg.chat_id

        # Валидация аргументов
        if len(args) < 2:
            return
        
        mod = args[1].lower()
        if mod not in self.MDS + ["mixed"]:
            return

        # Проверка лимита одновременных чатов
        if len(self._act) >= self.config["MAX_CHATS"] and cid not in self._act:
            logger.warning(f"Достигнут лимит чатов ({self.config['MAX_CHATS']})")
            return

        # Если уже идёт - останавливаем
        if cid in self._act:
            self._act.pop(cid, None)
            await asyncio.sleep(0.5)

        # Запускаем новую имитацию
        self._act[cid] = mod
        # Создаем таск, но не сохраняем ссылку (экономим память)
        asyncio.create_task(self._imt(cid, mod))

    async def imstopcmd(self, msg):
        """Остановить имитацию в текущем чате"""
        await msg.delete()
        cid = msg.chat_id
        self._act.pop(cid, None)

    async def imstopallcmd(self, msg):
        """Остановить имитацию во всех чатах"""
        await msg.delete()
        self._act.clear()

    async def imstatuscmd(self, msg):
        """Показать активные имитации"""
        if not self._act:
            text = "❌ Нет активных имитаций"
        else:
            text = "📊 Активные имитации:\n"
            for cid, mod in self._act.items():
                text += f"• Чат {cid}: `{mod}`\n"
        
        await msg.edit(text)