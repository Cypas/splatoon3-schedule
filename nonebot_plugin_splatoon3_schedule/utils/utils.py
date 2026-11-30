import datetime
import io
import os
import random

import cloudscraper
import httpx
from PIL import ImageFont, Image
from httpx import Response
from nonebot import logger
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .dataClass import TimeUtil
from ..config import plugin_config

DIR_RESOURCE = (
    f"{os.path.abspath(os.path.join(__file__, os.pardir, os.pardir))}/resource"
)
time_format_ymdh = "%Y-%m-%dT%H"
HTTP_TIME_OUT = 10.0  # 请求超时，秒
proxy_address = plugin_config.splatoon3_proxy_address

proxies = f"http://{proxy_address}" if proxy_address else None

# 背景 rgb颜色
dict_bg_rgb = {
    "Turf War": (24, 200, 26),
    "Ranked Challenge": (227, 68, 17),
    "Ranked Open": (24, 200, 26),
    "X Schedule": (14, 205, 147),
    "打工": (14, 203, 146),
    "活动": (223, 42, 119),
    "祭典": (103, 103, 114),
    "祭典时间-金黄": (234, 255, 61),
    "上-武器卡片-黄": (234, 255, 61),
    "下-武器卡片-蓝": (96, 58, 255),
    "上-武器卡片": (255, 148, 157),
    "下-武器卡片": (124, 217, 127),
    "祭典结算项目卡片": (63, 63, 70, 70),
}


def get_msg_id(platform, user_id):
    """获取 msg_id 字符串，提供统一格式"""
    msg_id = f"{platform}-{user_id}"
    return msg_id


def _build_scraper():
    """构造带重试的 cloudscraper session

    解决 Cloudflare 边缘主动关闭空闲 keep-alive 连接后，urllib3 复用到死连接
    抛 SSLEOFError(UNEXPECTED_EOF_WHILE_READING) 的问题：读失败时丢弃该连接换新
    连接重试。
    """
    scraper = cloudscraper.create_scraper()
    retry = Retry(
        total=3,
        connect=3,
        read=3,
        backoff_factor=0.6,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET", "HEAD"}),
        raise_on_status=False,
    )
    adapter = HTTPAdapter(
        max_retries=retry, pool_connections=10, pool_maxsize=10
    )
    scraper.mount("https://", adapter)
    scraper.mount("http://", adapter)
    return scraper


# 复用同一个 session（连接池 + 重试策略）
_scraper = _build_scraper()
# 直连专用 session：cloudscraper 会把请求中传入的 proxies 粘性写入 session.proxies，
# 复用同一个 session 时直连请求会被带上代理，因此直连必须使用从未设置过代理的 session
_direct_scraper = _build_scraper()


def cf_http_get(url: str):
    """cf get"""
    if proxy_address:
        try:
            cf_proxies = {
                "http": "http://{}".format(proxy_address),
                "https": "http://{}".format(proxy_address),
            }
            # 获取网页内容 代理访问
            res = _scraper.get(url, proxies=cf_proxies, timeout=HTTP_TIME_OUT)
        except Exception as e:
            # 可能是代理挂了，切换为直连模式再请求一次
            logger.warning("代理请求失败，将进行直连请求重试: {}".format(e))
            res = _direct_scraper.get(url, timeout=HTTP_TIME_OUT)
    else:
        # 获取网页内容
        res = _direct_scraper.get(url, timeout=HTTP_TIME_OUT)
    return res


async def async_http_get(url: str) -> Response:
    """async http_get"""
    async with httpx.AsyncClient(proxy=proxies) as client:
        response = await client.get(url, timeout=HTTP_TIME_OUT)
        return response


async def async_http_post(
    url: str, data: dict, with_proxy: bool = True, timeout: float = HTTP_TIME_OUT
) -> Response:
    """async http_post"""
    async with httpx.AsyncClient(proxy=proxies if with_proxy else None) as client:
        response = await client.post(url, json=data, timeout=timeout)
        return response


def http_get(url: str) -> Response:
    """http_get"""
    response = httpx.get(url, proxy=proxies, timeout=HTTP_TIME_OUT)
    return response


def multiple_replace(text, _dict):
    """批量替换文本"""
    for key in _dict:
        text = text.replace(key, _dict[key])
    return text


def get_expire_time() -> str:
    """计算过期时间 字符串 精确度为 ymdh"""
    # 计算过期时间
    time_now = get_time_now_china()
    time_now_h = time_now.hour
    # 计算过期时间字符串
    # 判断当前小时是奇数还是偶数
    expire_time: datetime
    if (time_now_h % 2) == 0:
        # 偶数
        expire_time = time_now + datetime.timedelta(hours=2)
    else:
        expire_time = time_now + datetime.timedelta(hours=1)
    expire_time_str = expire_time.strftime(time_format_ymdh).strip()
    return expire_time_str


def time_converter(time_str) -> datetime:
    """时间转换 年-月-日 时:分:秒"""
    # convert time to UTC+8
    dt = datetime.datetime.strptime(time_str, "%Y-%m-%dT%H:%M:%SZ")
    dt += datetime.timedelta(hours=8)
    return dt


def time_converter_yd(time_str):
    """时间转换 月-日"""
    dt = time_converter(time_str)
    return datetime.datetime.strftime(dt, "%m.%d")


def time_converter_hm(time_str):
    """时间转换 时:分"""
    dt = time_converter(time_str)
    return datetime.datetime.strftime(dt, "%H:%M")


def time_converter_h(time_str):
    """时间转换 时"""
    dt = time_converter(time_str)
    return datetime.datetime.strftime(dt, "%H")


def time_converter_mdhm(time_str):
    """时间转换 月-日 时:分"""
    dt = time_converter(time_str)
    return datetime.datetime.strftime(dt, "%m-%d %H:%M")


def time_converter_ymdhm(time_str):
    """时间转换 年-月-日 时:分"""
    dt = time_converter(time_str)
    return datetime.datetime.strftime(dt, "%Y-%m-%d %H:%M")


def time_converter_weekday(time_str):
    """时间转换 周几，如周一"""
    dt = time_converter(time_str)
    weekday = dt.weekday()
    return weekday


def get_time_ymd():
    """获取年月日"""
    dt = get_time_now_china().strftime("%Y-%m-%d")
    return dt


def get_time_y() -> int:
    """获取年"""
    year = get_time_now_china().year
    return year


def get_time_now_china() -> datetime.datetime:
    """获取中国所在东八区时间"""
    # 获取utc时间，然后转东8区时间
    utc_now = datetime.datetime.utcnow()
    convert_now = TimeUtil.convert_timezone(utc_now, "+8")
    return convert_now


def trigger_with_probability():
    """
    该函数有1/100的概率返回True（触发）
    """
    return random.random() < 0.03


def ttf_get_size(font: ImageFont.FreeTypeFont, text: str) -> tuple:
    """
    兼容pillow 9.5.0 版本 get_size函数的代码
    """
    # 替代 getsize()：计算文本宽高
    bbox = font.getbbox(text)  # 返回 (left, top, right, bottom)
    width = bbox[2] - bbox[0]  # 文本宽度
    height = bbox[3] - bbox[1]  # 文本高度
    time_text_size = (width, height)  # 与原 getsize() 返回格式一致
    return time_text_size


def get_image_size(img_data):
    # 通过pillow库获取图片宽高数据
    image = Image.open(io.BytesIO(img_data))
    width, height = image.size
    image.close()
    return width, height
