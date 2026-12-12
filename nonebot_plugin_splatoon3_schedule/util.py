import asyncio

from .config import plugin_config
from .data.utils import get_or_set_plugin_data
from .image.image import (
    get_save_temp_image,
    get_stages_image,
    get_coop_stages_image,
    get_events_image,
)
from .utils.cos_upload import cos_uploader, cos_upload_file
from .utils.keyboard import qq_build_markdown, qq_build_keyboard
from .utils.utils import get_time_now_china, trigger_with_probability, get_image_size
from .data import db_control, db_image, get_newest_event_or_coop
from .utils.bot import *


def get_weapon_info_test() -> bool:
    """测试武器数据库能否取到数据"""
    res = db_image.get_weapon_info("", "", "", "")
    if res is not None:
        return True
    else:
        return False


def write_weapon_trans_dict() -> None:
    """写出武器翻译字典"""
    weapon_trans_dict = db_image.get_all_weapon_info()
    if len(weapon_trans_dict) > 0:
        with open("weapon_trans_dict.txt", "a", encoding="utf-8") as file:
            file.write("{")
            for val in weapon_trans_dict:
                # s += '"' + val["name"] + '":"' + val["zh_name"] + '",'
                s = '"{}":"{}",'.format(val["name"], val["zh_name"])
                file.write(s)
            file.write("}")


def write_weapon_father_dict() -> None:
    """写出武器父级分类字典"""
    weapon_father_dict = db_image.get_all_weapon_info()
    if len(weapon_father_dict) > 0:
        with open("weapon_father_dict.txt", "a", encoding="utf-8") as file:
            file.write("{")
            for val in weapon_father_dict:
                s = '"{}":"{}",'.format(val["name"], val["zh_father_class"])
                file.write(s)
            file.write("}")


async def cron_job(bot: Bot, bot_adapter: str, bot_id: str):
    """定时任务， 每1分钟每个bot执行"""
    push_jobs = db_control.get_all_push(bot_adapter, bot_id)
    now = get_time_now_china()

    if not isinstance(bot, (Kook_Bot, QQ_Bot, Dc_Bot)):
        return

    # 两小时推送一次
    if not (now.hour % 2 == 0 and now.minute == 0):
        # logger.info(f"不在时间段，当前时间{now.hour} : {now.minute}")
        return
    if len(push_jobs) > 0:
        for _push_job in push_jobs:
            # active_push = push_job.get("active_push")
            msg_source_type = _push_job.get("msg_source_type")
            msg_source_id = _push_job.get("msg_source_id")
            # 目前仅开启频道推送
            if msg_source_type == "channel":
                await send_push(bot, msg_source_id)


async def push_job(bot: Bot, bot_adapter: str, bot_id: str):
    """推送定时任务， 每两小时执行一次"""
    push_jobs = db_control.get_all_push(bot_adapter, bot_id)

    if not isinstance(bot, (Kook_Bot, QQ_Bot, Dc_Bot)):
        return

    if len(push_jobs) > 0:
        for _push_job in push_jobs:
            # active_push = push_job.get("active_push")
            msg_source_type = _push_job.get("msg_source_type")
            msg_source_id = _push_job.get("msg_source_id")
            # 目前仅开启频道推送
            if msg_source_type == "channel":
                await send_push(bot, msg_source_id)


async def send_push(bot: Bot, source_id):
    """频道主动推送"""
    logger.info(f"即将主动推送消息")
    # 发送 图
    func = get_stages_image
    num_list = [0]
    contest_match = None
    rule_match = None
    is_cache, image = await get_save_temp_image(
        "图", func, num_list, contest_match, rule_match
    )
    await send_channel_msg(bot, source_id, image)
    await asyncio.sleep(1)
    # 发送 工
    func = get_coop_stages_image
    _all = False
    is_cache, image = await get_save_temp_image("工", func, _all)
    await send_channel_msg(bot, source_id, image)
    await asyncio.sleep(1)
    # 发送 活动
    func = get_events_image
    is_cache, image = await get_save_temp_image("活动", func)
    await send_channel_msg(bot, source_id=source_id, msg=image)


async def send_msg(
    bot: Bot, event: Event, msg: str | bytes, is_ad=False, is_cache=True
):
    """公用send_msg"""
    # 指定回复模式
    reply_mode = plugin_config.splatoon3_reply_mode
    ad_msg = "如果小鱿鱿帮助到了你，请帮忙去github仓库点个star吧~谢谢~\nhttps://github.com/Cypas/splatoon3-schedule"
    if isinstance(msg, str):
        # 文字消息
        if isinstance(bot, V11_Bot):
            await bot.send(
                event, message=V11_MsgSeg.text(msg), reply_message=reply_mode
            )
        elif isinstance(bot, V12_Bot):
            await bot.send(
                event, message=V12_MsgSeg.text(msg), reply_message=reply_mode
            )
        elif isinstance(bot, Tg_Bot):
            if reply_mode:
                await bot.send(
                    event, msg, reply_to_message_id=event.dict().get("message_id")
                )
            else:
                await bot.send(event, msg)
        elif isinstance(bot, Kook_Bot):
            await bot.send(
                event, message=Kook_MsgSeg.text(msg), reply_sender=reply_mode
            )
        elif isinstance(bot, QQ_Bot):
            try:
                await bot.send(event, message=QQ_MsgSeg.text(msg))
            except QQ_ActionFailed as e:
                if "消息被去重" in str(e):
                    pass
                else:
                    logger.warning(f"QQ send msg error: {e}")
        elif isinstance(bot, Dc_Bot):
            await bot.send(
                event, message=Dc_MsgSeg.text(msg), reply_message=reply_mode
            )

    elif isinstance(msg, bytes):
        # 图片
        img = msg
        if isinstance(bot, V11_Bot):
            try:
                await bot.send(
                    event,
                    message=V11_MsgSeg.image(file=img, cache=False),
                    reply_message=reply_mode,
                )
            except Exception as e:
                logger.warning(f"QQBot send error: {e}")
        elif isinstance(bot, V12_Bot):
            # onebot12协议需要先上传文件获取file_id后才能发送图片
            try:
                resp = await bot.upload_file(type="data", name="temp.png", data=img)
                file_id = resp["file_id"]
                if file_id:
                    await bot.send(
                        event,
                        message=V12_MsgSeg.image(file_id=file_id),
                        reply_message=reply_mode,
                    )
            except Exception as e:
                logger.warning(f"QQBot send error: {e}")
        elif isinstance(bot, Tg_Bot):
            if reply_mode:
                await bot.send(
                    event,
                    Tg_File.photo(img),
                    reply_to_message_id=event.dict().get("message_id"),
                )
            else:
                await bot.send(event, Tg_File.photo(img))
        elif isinstance(bot, Kook_Bot):
            url = await bot.upload_file(img)
            # logger.info("url:" + url)
            await bot.send(event, Kook_MsgSeg.image(url), reply_sender=reply_mode)
        elif isinstance(bot, QQ_Bot):
            # 目前q群只支持url图片，得想办法上传图片获取url
            url, image_size = await get_image_url_and_size(img)
            # logger.info("url:" + url)
            try:
                if plugin_config.splatoon3_qq_md_mode:
                    user_id = event.get_user_id()
                    qq_md = await get_qq_md(user_id, image_size, url)
                    await bot.send(event, qq_md)
                else:
                    await bot.send(event, message=QQ_MsgSeg.image(url))
            except QQ_ActionFailed as e:
                if "消息被去重" in str(e):
                    pass
                elif "富媒体文件格式不支持" in str(e):
                    url, image_size = await get_image_url_and_size(img)
                    logger.info("图片上传失败，重新强制上传，url:" + url)
                    await bot.send(event, message=QQ_MsgSeg.image(url))
                else:
                    logger.warning(f"QQ send msg error: {e}")
        elif isinstance(bot, Dc_Bot):
            await bot.send(
                event,
                message=Dc_MsgSeg.attachment(file="temp.png", content=img),
                reply_message=reply_mode,
            )

    if not is_ad and trigger_with_probability():
        if isinstance(bot, QQ_Bot):
            ad_msg = ad_msg.replace(".", "点")
        await send_msg(bot, event, ad_msg, is_ad=True)


async def get_image_url_and_size(img_data: bytes) -> tuple[str, tuple[int, int]]:
    """通过cos图床或kook图床获取图片url"""
    url = ""
    image_size = (300, 300)
    # 优先使用腾讯cos上传
    if plugin_config.splatoon3_cos_config.enabled and cos_uploader.client is not None:
        url, image_size = cos_upload_file(img_data)
        if url:
            return url, image_size
        else:
            logger.warning("腾讯cos上传失败，使用kook上传")

    # 使用kook的接口传图片
    kook_bot = None
    bots = nonebot.get_bots()
    for k, b in bots.items():
        if isinstance(b, Kook_Bot):
            kook_bot = b
            break
    if kook_bot is not None:
        # 使用kook的接口传图片
        url = await kook_bot.upload_file(img_data)
        image_size = get_image_size(img_data)
        if url:
            channel_id = plugin_config.splatoon3_kk_channel_waste_chat_id
            await kook_bot.send_channel_msg(
                channel_id=channel_id, message=Kook_MsgSeg.image(url)
            )
    return url, image_size


async def send_channel_msg(bot: Bot, source_id, msg: str | bytes):
    """公用发送频道消息"""
    if isinstance(msg, str):
        # 文字消息
        if isinstance(bot, Kook_Bot):
            await bot.send_channel_msg(
                channel_id=source_id, message=Kook_MsgSeg.text(msg)
            )
        elif isinstance(bot, QQ_Bot):
            try:
                await bot.send_to_channel(
                    channel_id=source_id, message=QQ_MsgSeg.text(msg)
                )
            except QQ_AuditException as e:
                logger.warning(f"主动消息审核结果为{e.__dict__}")
            except QQ_ActionFailed as e:
                logger.warning(f"主动消息发送失败，api操作结果为{e.__dict__}")
        elif isinstance(bot, Tg_Bot):
            await bot.send_message(chat_id=source_id, text=msg)
        elif isinstance(bot, Dc_Bot):
            try:
                await bot.send_to(channel_id=source_id, message=Dc_MsgSeg.text(msg))
            except Exception as e:
                logger.warning(f"Discord channel msg send error: {e}")
    elif isinstance(msg, bytes):
        # 图片
        img = msg
        if isinstance(bot, Kook_Bot):
            url = await bot.upload_file(img)
            await bot.send_channel_msg(
                channel_id=source_id, message=Kook_MsgSeg.image(url)
            )
        elif isinstance(bot, QQ_Bot):
            try:
                await bot.send_to_channel(
                    channel_id=source_id, message=QQ_MsgSeg.file_image(img)
                )
            except QQ_AuditException as e:
                logger.warning(f"主动消息审核结果为{e.__dict__}")
            except QQ_ActionFailed as e:
                logger.warning(f"主动消息发送失败，api操作结果为{e.__dict__}")
        elif isinstance(bot, Tg_Bot):
            await bot.send_photo(source_id, img)
        elif isinstance(bot, Dc_Bot):
            try:
                await bot.send_to(
                    channel_id=source_id,
                    message=Dc_MsgSeg.attachment(file="temp.png", content=img),
                )
            except Exception as e:
                logger.warning(f"Discord channel attachment send error: {e}")


async def send_private_msg(bot: Bot, source_id, msg: str | bytes, event=None):
    """公用发送私聊消息"""
    if isinstance(msg, str):
        # 文字消息
        if isinstance(bot, Kook_Bot):
            await bot.send_private_msg(user_id=source_id, message=Kook_MsgSeg.text(msg))
        elif isinstance(bot, QQ_Bot):
            try:
                if event:
                    await bot.send_to_dms(
                        guild_id=event.guild_id, message=msg, msg_id=event.id
                    )
            except QQ_AuditException as e:
                logger.warning(f"主动消息审核结果为{e.__dict__}")
            except QQ_ActionFailed as e:
                logger.warning(f"主动消息发送失败，api操作结果为{e.__dict__}")
        elif isinstance(bot, Tg_Bot):
            await bot.send_message(chat_id=source_id, text=msg)
        elif isinstance(bot, Dc_Bot):
            channel = await bot.create_DM(recipient_id=source_id)
            await bot.send_to(channel_id=channel.id, message=Dc_MsgSeg.text(msg))

    elif isinstance(msg, bytes):
        # 图片
        img = msg
        if isinstance(bot, Kook_Bot):
            url = await bot.upload_file(img)
            await bot.send_private_msg(
                user_id=source_id, message=Kook_MsgSeg.image(url)
            )
        elif isinstance(bot, QQ_Bot):
            try:
                await bot.send_to_dms(
                    guild_id=event.guild_id,
                    message=QQ_MsgSeg.file_image(img),
                    msg_id=event.id,
                )
            except QQ_AuditException as e:
                logger.warning(f"主动消息审核结果为{e.__dict__}")
            except QQ_ActionFailed as e:
                logger.warning(f"主动消息发送失败，api操作结果为{e.__dict__}")
        elif isinstance(bot, Tg_Bot):
            await bot.send_photo(source_id, img)
        elif isinstance(bot, Dc_Bot):
            channel = await bot.create_DM(recipient_id=source_id)
            await bot.send_to(
                channel_id=channel.id,
                message=Dc_MsgSeg.attachment(file="temp.png", content=img),
            )


async def get_qq_md(user_id: str, img_size: tuple[int, int], url: str) -> QQ_Msg:
    """日程md结构"""
    image_width, image_height = img_size

    text_start = get_newest_event_or_coop() or "发送/帮助 查看详细用法"
    text_start = md_text_replace(text_start)

    # text_end作为公告消息
    text_notice = await get_or_set_plugin_data("splatoon3_bot_notice")
    if text_notice:
        text_end = "公告消息:" + md_text_replace(text_notice)
    else:
        text_end = ""

    md_content = ""
    if user_id:
        md_content += "{at_user_id} "
    md_content += """{text_start}
![{img_size}]({img_url})
> {text_end}
"""
    params = {
        "text_start": f"{text_start}",
        "img_size": f"img#{image_width}px #{image_height}px",
        "img_url": f"{url}",
    }
    if user_id:
        params["at_user_id"] = f"<@{user_id}>"

    if text_end:
        params["text_end"] = md_text_replace(text_end)

    buttons = [
        [
            {"text": "图图", "data": "/图图"},
            {"text": "开放", "data": "/012开放", "style": 1},
            {"text": "活动", "data": "/活动"},
            {"text": "打工", "data": "/全部工"},
        ],
        [
            {"text": "配装推荐", "data": "/配装"},
            {"text": "随机武器", "data": "/随机武器"},
        ],
        [
            {"text": "ns好友状态", "data": "/nsfr"},
            {"text": "查对战或打工战绩", "data": "/last"},
            {"text": "日程查询详细用法", "data": "/帮助"},
        ],
    ]
    return build_markdown(md_content, params, buttons)


def md_text_replace(text: str):
    return text.replace("\\n", "\r").replace("\n", "\r").replace("\\r", "\r")


def build_markdown(md_content, params, buttons=None) -> QQ_Msg:
    """
    自定义md构建器，返回适配器能直接使用的md消息结构体
    :param md_content: 模板字符串
    :param params: 字典，模板字符串中的占位符
    :param buttons: 按钮列表，每个元素为按钮字典
    """
    md = qq_build_markdown(md_content, params)

    msg = [QQ_MsgSeg.markdown(md)]
    if buttons:
        keyboard = qq_build_keyboard(buttons)
        msg.append(QQ_MsgSeg.keyboard(keyboard))
    return QQ_Msg(msg)
