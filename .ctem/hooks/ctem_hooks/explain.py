"""CTEM-EXPLAIN header parsing and the plain-language consent text (Traditional Chinese labels)."""
import re

FIELDS = ("WHAT", "WHY", "RISK", "EXPECT")
MIN_LEN = 8
MAX_LEN = 400
_FIELD_RE = re.compile(r"^#\s*(WHAT|WHY|RISK|EXPECT)\s*:\s*(.*)$", re.I)

TEMPLATE = (
    "# CTEM-EXPLAIN\n"
    "# WHAT: <做什麼：用一句白話說明這條指令在做什麼>\n"
    "# WHY: <為什麼：為何現在需要執行，對應哪個 CTEM 階段目標>\n"
    "# RISK: <風險：對目標系統與網路可能造成的影響>\n"
    "# EXPECT: <預期結果：執行後會看到什麼>"
)

LABELS = {"WHAT": "做什麼", "WHY": "為什麼", "RISK": "風險", "EXPECT": "預期結果"}
LEVEL_TITLES = {2: "L2 掃描／探測類", 3: "L3 攻擊／高風險類"}


def parse_header(command):
    """Return (fields dict or None, error string or None). The header must open the command."""
    lines = command.replace("\r", "").split("\n")
    i = 0
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i >= len(lines) or lines[i].strip().upper() != "# CTEM-EXPLAIN":
        return None, "missing '# CTEM-EXPLAIN' header at the start of the command"
    fields = {}
    cur = None
    i += 1
    while i < len(lines) and lines[i].lstrip().startswith("#"):
        m = _FIELD_RE.match(lines[i].strip())
        if m:
            cur = m.group(1).upper()
            if cur in fields:
                return None, "duplicate %s field" % cur
            fields[cur] = m.group(2).strip()
        elif cur:
            fields[cur] += " " + lines[i].strip().lstrip("#").strip()
        i += 1
    missing = [f for f in FIELDS if f not in fields]
    if missing:
        return None, "missing field(s): " + ", ".join(missing)
    for f in FIELDS:
        v = fields[f]
        if len(v) < MIN_LEN or re.fullmatch(r"<.*>|\.\.\.|tbd|todo|n/?a", v, re.I):
            return None, "%s is empty or a placeholder" % f
        if len(v) > MAX_LEN:
            fields[f] = v[:MAX_LEN - 1] + "…"
    return fields, None


def missing_reason(err):
    return ("This command needs a plain-language explanation for the non-security operator, but %s. "
            "Re-issue the same command with this header as its first lines (write it in the operator's language):\n%s" % (err, TEMPLATE))


def short_command(command, limit=240):
    body = [l for l in command.split("\n") if not l.lstrip().startswith("#")]
    text = " ; ".join(l.strip() for l in body if l.strip())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def consent_text(level, cls, fields, command, targets_desc, phase, batch):
    lines = ["【CTEM 同意請求｜%s（%s）】" % (LEVEL_TITLES.get(level, "L%d" % level), cls)]
    for f in FIELDS:
        lines.append("%s：%s" % (LABELS[f], fields[f]))
    lines.append("────────")
    lines.append("指令：" + short_command(command))
    lines.append("目標：%s（已確認在 Scoping 範圍內）" % targets_desc)
    if batch:
        lines.append("同意方式：同意後，「%s」階段內同類（%s）且仍在範圍內的指令將不再逐次詢問。" % (phase, cls))
    else:
        lines.append("同意方式：此類指令每次都需要單獨同意。")
    return "\n".join(lines)
