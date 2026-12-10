"""Independent AI extraction for alumni job descriptions."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

from ai_settings import _NoRedirect, _valid_base_url
from credentials import _keyring


CONFIG = Path(__file__).resolve().parent / "alumni_job_ai_config.json"
SERVICE = "AR Alumni Job AI"
ACCOUNT = "api_key"
FIELDS = ("title", "work_location", "attendance_mode", "job_categories", "min_days_per_week", "latest_arrival_date")
CATEGORIES = {"日常实习", "可转正", "校招", "社职"}
ATTENDANCE = {"线上", "线下", "线上线下结合"}
DAYS = {f"{number}天" for number in range(1, 6)}
DEFAULT_PROMPT = (
    "你是岗位 JD 信息提取助手。只依据提供的 JD 原文提取明确的信息，不猜测、不补造。"
    "岗位名称保留原意；出勤方式只能是线上、线下、线上线下结合；"
    "每周最少到岗天数只能是 1天 至 5天；岗位类别可多选日常实习、可转正、校招、社职。"
    "最晚到岗日期须为 YYYY-MM-DD。没有明确信息的字段不要返回。"
    "只返回 JSON 对象，键为 title、work_location、attendance_mode、job_categories、min_days_per_week、latest_arrival_date。"
)

DIRECT_CITIES = ("北京", "上海", "天津", "重庆", "香港", "澳门")
BARE_CITIES = set("广州 深圳 杭州 南京 苏州 成都 武汉 西安 长沙 郑州 济南 青岛 厦门 福州 合肥 南昌 昆明 贵阳 南宁 海口 三亚 哈尔滨 长春 沈阳 大连 石家庄 太原 呼和浩特 银川 兰州 西宁 乌鲁木齐 拉萨 宁波 温州 无锡 常州 南通 扬州 镇江 徐州 盐城 泰州 嘉兴 绍兴 金华 台州 湖州 舟山 衢州 丽水 惠州 东莞 佛山 珠海 中山 江门 湛江 汕头 肇庆 韶关 清远 潮州 揭阳 南阳 洛阳 开封 安阳 新乡 商丘 信阳 平顶山 许昌 焦作 菏泽 烟台 威海 潍坊 临沂 淄博 济宁 泰安 日照 枣庄 德州 聊城 滨州 东营 襄阳 宜昌 荆州 黄石 十堰 鄂州 孝感 黄冈 咸宁 荆门 株洲 湘潭 衡阳 岳阳 常德 益阳 郴州 永州 怀化 邵阳 娄底 绵阳 德阳 乐山 宜宾 泸州 南充 达州 自贡 攀枝花 曲靖 玉溪 大理 桂林 柳州 北海 梧州 钦州 百色 河池 遵义 六盘水 安顺 秦皇岛 唐山 保定 廊坊 沧州 邯郸 邢台 张家口 承德 大同 运城 临汾 晋中 忻州 包头 鄂尔多斯 赤峰 通辽 呼伦贝尔 宝鸡 咸阳 榆林 延安 汉中 渭南 天水 酒泉 嘉峪关 吴忠 固原 石嘴山 克拉玛依 吐鲁番 哈密 阿克苏 喀什 伊宁 日喀则 林芝 台北 高雄 台中 台南 新北 桃园 新竹 基隆".split())
LOCATION_DETAILS = re.compile(r"区|县|路|街|道|镇|乡|园区|大厦|写字楼|号|栋|幢|楼|室|层|广场")


def _city_only_location(value: str) -> str:
    """Keep model output at city level, dropping uncertain detailed addresses."""
    cities = []
    for part in re.split(r"[/／、,，;；|]", value):
        part = re.sub(r"^(?:工作|办公|岗位)?地点\s*[:：]?\s*", "", part.strip())
        part = re.sub(r"^[\u4e00-\u9fff]{2,8}(?:省|自治区)", "", part)
        if not part:
            continue
        direct = next((city for city in DIRECT_CITIES if part.startswith(city)), None)
        if direct:
            city = direct
        else:
            match = re.match(r"^([\u4e00-\u9fff]{2,8})市", part)
            if match:
                city = match.group(1)
            elif LOCATION_DETAILS.search(part):
                continue
            elif part in BARE_CITIES:
                city = part
            else:
                continue
        if city not in cities:
            cities.append(city)
    return "、".join(cities)


def _key() -> str:
    if "ALUMNI_JOB_AI_API_KEY" in os.environ:
        return os.environ["ALUMNI_JOB_AI_API_KEY"]
    return _keyring().get_password(SERVICE, ACCOUNT) or ""


def read_settings() -> dict:
    if "ALUMNI_JOB_AI_BASE_URL" in os.environ:
        return {"base_url": _valid_base_url(os.environ["ALUMNI_JOB_AI_BASE_URL"]),
                "model": os.environ.get("ALUMNI_JOB_AI_MODEL", ""),
                "prompt": os.environ.get("ALUMNI_JOB_AI_PROMPT") or DEFAULT_PROMPT, "has_key": bool(_key()), "managed": True}
    try:
        data = json.loads(CONFIG.read_text(encoding="utf-8"))
    except FileNotFoundError:
        data = {}
    if not isinstance(data, dict):
        raise ValueError("校友 JD AI 设置无效")
    return {"base_url": data.get("base_url", ""), "model": data.get("model", ""),
            "prompt": data.get("prompt", DEFAULT_PROMPT), "has_key": bool(_key()), "managed": False}


def save_settings(payload: dict) -> dict:
    if read_settings()["managed"]:
        raise ValueError("服务器的校友 JD AI 设置由部署环境变量管理")
    if not isinstance(payload, dict):
        raise ValueError("设置格式无效")
    if not isinstance(payload.get("base_url", ""), str):
        raise ValueError("API 基础地址无效")
    base_url = _valid_base_url(payload.get("base_url", ""))
    model, prompt, api_key = (payload.get(key, "") for key in ("model", "prompt", "api_key"))
    if not isinstance(model, str) or not 1 <= len(model.strip()) <= 200 or not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 16000:
        raise ValueError("请填写模型 ID 和提示词")
    if not isinstance(api_key, str) or len(api_key) > 4096:
        raise ValueError("API Key 无效")
    if api_key.strip():
        _keyring().set_password(SERVICE, ACCOUNT, api_key.strip())
    temporary = CONFIG.with_suffix(".json.tmp")
    temporary.write_text(json.dumps({"base_url": base_url, "model": model.strip(), "prompt": prompt.strip()}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, CONFIG)
    return read_settings()


def parse_job(body: str) -> dict:
    if not isinstance(body, str) or not 1 <= len(body.strip()) <= 12000:
        raise ValueError("请先粘贴岗位 JD，最多 12000 字")
    settings = read_settings()
    if not settings["base_url"] or not settings["model"]:
        raise ValueError("校友 JD AI 尚未配置，请先在后台设置，或手动填写右侧信息")
    key = _key()
    if not key and not settings["base_url"].startswith(("http://127.0.0.1", "http://localhost")):
        raise ValueError("校友 JD AI 尚未设置 API Key")
    payload = {"model": settings["model"], "messages": [
        {"role": "system", "content": settings["prompt"] + "\n只返回可解析的字段，不要包含 Markdown。"},
        {"role": "user", "content": body.strip()},
    ]}
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    request = urllib.request.Request(settings["base_url"] + "/chat/completions", data=json.dumps(payload, ensure_ascii=False).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=90) as response:
            raw = response.read(1024 * 1024 + 1)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise RuntimeError("JD 解析 AI 未找到模型或接口，请核对模型 ID 和 API 基础地址") from None
        raise RuntimeError(f"JD 解析 AI 返回 HTTP {error.code}") from None
    except (urllib.error.URLError, TimeoutError):
        raise RuntimeError("无法连接 JD 解析 AI，请稍后重试或手动填写") from None
    if len(raw) > 1024 * 1024:
        raise RuntimeError("JD 解析 AI 响应过大")
    try:
        answer = json.loads(raw)["choices"][0]["message"]["content"].strip()
        answer = re.sub(r"^```(?:json)?\s*|\s*```$", "", answer, flags=re.IGNORECASE)
        proposed = json.loads(answer[answer.index("{"):answer.rindex("}") + 1])
        if not isinstance(proposed, dict):
            raise ValueError
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        raise RuntimeError("JD 解析 AI 返回格式不兼容，请手动填写") from None
    result = {}
    title = proposed.get("title")
    if isinstance(title, str) and 1 <= len(title.strip()) <= 120:
        result["title"] = title.strip()
    location = proposed.get("work_location")
    if isinstance(location, str) and 1 <= len(location.strip()) <= 200:
        city = _city_only_location(location)
        if city:
            result["work_location"] = city
    for name, options in (("attendance_mode", ATTENDANCE), ("min_days_per_week", DAYS)):
        value = proposed.get(name)
        if isinstance(value, str) and value in options:
            result[name] = value
    categories = proposed.get("job_categories")
    if isinstance(categories, list):
        selected = list(dict.fromkeys(item for item in categories if isinstance(item, str) and item in CATEGORIES))
        if selected:
            result["job_categories"] = selected
    value = proposed.get("latest_arrival_date")
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        try:
            date.fromisoformat(value)
            result["latest_arrival_date"] = value
        except ValueError:
            pass
    return {"fields": result}


def test_connection() -> dict:
    result = parse_job("招聘产品经理，工作地点上海市徐汇区古美路1528号，线下办公，每周至少到岗3天，日常实习。")
    return {"ok": True, "model": read_settings()["model"], "fields": result["fields"]}
