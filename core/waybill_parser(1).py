import re


FIELD_LABELS = {
    "receiver_name": ("取件人姓名", "取件人", "收件人姓名", "收件人", "姓名"),
    "receiver_address": ("地址", "取件地址", "收件地址"),
    "receiver_phone": ("电话", "手机号", "手机", "联系电话"),
    "tracking_no": ("快递单号", "运单号", "物流单号", "单号"),
}


def parse_waybill_text(text):
    text = normalize_ocr_text(text)
    fields = {
        "receiver_name": "",
        "receiver_address": "",
        "receiver_phone": "",
        "tracking_no": "",
    }

    for key, labels in FIELD_LABELS.items():
        for label in labels:
            value = extract_value_after_label(text, label)
            if value:
                fields[key] = clean_field_value(key, value)
                break

    if not fields["receiver_phone"]:
        match = re.search(r"1[3-9]\d{9}", re.sub(r"\s+", "", text))
        if match:
            fields["receiver_phone"] = match.group(0)

    if not fields["tracking_no"]:
        match = re.search(r"(?:\d[\s|]*){10,24}", text)
        if match:
            fields["tracking_no"] = re.sub(r"\D", "", match.group(0))

    return fields


def normalize_ocr_text(text):
    text = text or ""
    text = text.replace("：", ":")
    text = text.replace("|", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n+", "\n", text)
    return text.strip()


def extract_value_after_label(text, label):
    pattern = rf"{re.escape(label)}\s*:?\s*([^\n]+)"
    match = re.search(pattern, text, re.IGNORECASE)
    return match.group(1).strip() if match else ""


def clean_field_value(key, value):
    value = value.strip(" :：,，;；")

    if key == "receiver_phone":
        match = re.search(r"1[3-9]\d{9}", re.sub(r"\s+", "", value))
        return match.group(0) if match else ""

    if key == "tracking_no":
        return re.sub(r"\D", "", value)

    if key in ("receiver_name", "receiver_address"):
        value = re.split(r"\s+(?:地址|电话|快递单号|运单号|物流单号|单号)\s*:?", value)[0]
        return value.strip()

    return value
