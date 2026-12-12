"""Компоненты схемы -> сгруппированные позиции с наименованием по-русски."""
import re

# префикс обозначения: (заголовок группы, название одиночной позиции)
GROUPS = {}
for _keys, _many, _one in (
        ("A", "Устройства", "Устройство"), ("B MK BM", "Датчики и преобразователи", ""),
        ("LS BA SP", "Громкоговорители и излучатели", ""), ("BT GB", "Батареи", "Батарея"),
        ("C", "Конденсаторы", "Конденсатор"), ("DA", "Микросхемы аналоговые", "Микросхема"),
        ("DD", "Микросхемы цифровые", "Микросхема"), ("U IC", "Микросхемы", "Микросхема"),
        ("F FU", "Предохранители", "Предохранитель"), ("HL LED", "Светодиоды", "Светодиод"), ("K", "Реле", "Реле"),
        ("L FB", "Дроссели", "Дроссель"), ("M", "Двигатели", "Двигатель"), ("R", "Резисторы", "Резистор"),
        ("RN", "Резисторные сборки", "Резисторная сборка"), ("RP RV", "Резисторы переменные", "Резистор переменный"),
        ("RT TH", "Терморезисторы", "Терморезистор"), ("RU", "Варисторы", "Варистор"),
        ("SA SB SW S", "Кнопки и переключатели", ""), ("T TV", "Трансформаторы", "Трансформатор"),
        ("D VD", "Диоды", "Диод"), ("VT Q", "Транзисторы", "Транзистор"),
        ("X XP XS XT J P CN", "Соединители", "Соединитель"), ("ZQ Y", "Генераторы и резонаторы", ""),
        ("TP", "Контрольные точки", "Контрольная точка"), ("H MH", "Крепёж", "")):
    for _k in _keys.split():
        GROUPS[_k] = (_many, _one)

ALIASES = {
    "name": ("Наименование",),
    "note": ("Примечание", "Note"),
    "pn": ("PartNumber", "Part Number", "MPN", "PN", "MP", "Manufacturer Part Number", "Mfr Part", "Mfr. Part #", "Заказной номер"),
    "mfr": ("Manufacturer", "Manufacturer Name", "Mfr", "MF", "Производитель"),
    "lcsc": ("LCSC Part", "LCSC", "LCSC Part #", "JLCPCB Part", "JLCPCB Parts", "lcpcb_parts"),
    "volt": ("Voltage", "Напряжение"),
    "tol": ("Tolerance", "Допуск"),
    "diel": ("Dielectric", "Диэлектрик"),
}
_MULT = {"R": {"": "Ом", "R": "Ом", "r": "Ом", "m": "мОм", "k": "кОм", "K": "кОм", "к": "кОм", "M": "МОм", "М": "МОм", "G": "ГОм"},
         "C": {"p": "пФ", "n": "нФ", "u": "мкФ", "µ": "мкФ", "μ": "мкФ", "m": "мФ"},
         "L": {"n": "нГн", "u": "мкГн", "µ": "мкГн", "μ": "мкГн", "m": "мГн"}}
_UNIT = {"R": "(?:Ohms?|ohms?|Ω|Ω|Ом)?", "C": "(?:F|Ф)?", "L": "(?:H|Гн)?"}


def _norm(s):
    return re.sub(r"[\s_.#-]", "", s).lower()


def field(fields, key):
    low = {_norm(k): v for k, v in fields.items()}
    for a in ALIASES[key]:
        v = low.get(_norm(a), "").strip()
        if v and v not in ("~", "-", "?"):
            return v
    return ""


def split_ref(ref):
    m = re.match(r"(.*?)(\d*)$", ref, re.S)
    return m.group(1), int(m.group(2) or 0)


def kind(prefix):
    if prefix in ("R", "C", "L"):
        return prefix
    if GROUPS.get(prefix, ("",))[0] == "Соединители":
        return "X"
    return {"HL": "HL", "LED": "HL", "ZQ": "ZQ", "Y": "ZQ", "F": "F", "FU": "F"}.get(prefix, "")


def nominal(k, text):
    """'4k7' -> '4,7 кОм'; '100nF/50V' -> '100 нФ, 50 В'; непонятное -> None"""
    m = re.match(r"(\d+(?:[.,]\d+)?)\s*([%s]?)(\d*)\s*%s(?=$|[\s,;/(±])" % ("".join(_MULT[k]), _UNIT[k]), text)
    if not m:
        return None
    n, mult, frac = m.groups()
    if mult not in _MULT[k] or (frac and (not mult or re.search("[.,]", n))):
        return None
    n = (n + ("," + frac if frac else "")).replace(".", ",")
    rest = rus_units(text[m.end():].strip(" ,;/"), "V", "В")
    return "%s %s%s" % (n, _MULT[k][mult], ", " + rest if rest else "")


def size(fp):
    m = re.search(r"_(\d{4,5})_\d{4,5}Metric", fp) or \
        re.search(r"(?<!\d)(01005|0201|0402|0603|0805|1206|1210|1812|2010|2512)(?!\d)", fp.rpartition(":")[2])
    return m.group(1) if m else ""


def package(fp):
    """Короткое имя корпуса из посадочного места."""
    if size(fp):
        return size(fp)
    lib, _, name = fp.rpartition(":")
    if lib.startswith("Connector"):
        return name
    short = re.split(r"_|-1EP", re.sub(r"^(D|L|C|CP|R|LED|Fuse|Crystal_SMD|Crystal|Oscillator_SMD)_", "", name))[0]
    return short if re.search(r"\d", short) or short == "SMA" else name


def rus_units(s, unit, rus):
    return re.sub(r"(\d)\s*%s\b" % unit, r"\1 " + rus, s)


def join(*parts, **kw):
    return kw.get("sep", ", ").join(p for p in parts if p)


def describe(comp):
    """(наименование, примечание, заказной номер, нужно ли уточнить)"""
    f, val, fp = comp.fields, comp.value.strip(), comp.footprint
    prefix = split_ref(comp.ref)[0]
    k = kind(prefix)
    note, pn = field(f, "note"), field(f, "pn")
    if k == "X":
        m = re.match(r"(.+?)\s*\((.*)\)$", val)      # «IDC-10 (датчики)»: пояснение в скобках -> в примечание
        if m:
            val, note = m.group(1), note or m.group(2)
    if field(f, "name"):
        return field(f, "name"), note, pn, False
    comma = val.replace(".", ",")
    if k in ("R", "C", "L"):
        nom = nominal(k, val)
        if not nom:
            return val, note, pn or (val if k == "L" else ""), False
        tol = field(f, "tol")
        tol = "" if tol in nom else tol if not tol[:1].isdigit() else "±" + tol
        volt = "" if re.search(r"\d В\b", nom) else rus_units(field(f, "volt").replace(".", ","), "V", "В")
        spec = join(volt, field(f, "diel")) if k == "C" else ""
        case = size(fp) or (package(fp) if k == "L" else "")
        return join(case, join(nom, spec, tol), sep=" "), note, pn, k == "L" and not pn
    if k == "F":
        return join(size(fp), rus_units(comma, "A", "А"), sep=" "), note, pn, not pn
    if k == "HL":
        return join(size(fp), val if pn and pn in val else join(val, pn), sep=" "), note, pn, not pn
    if k == "ZQ":
        what = "Генератор кварцевый" if "Oscillator" in fp else "Резонатор кварцевый"
        freq = rus_units(rus_units(comma, "MHz", "МГц"), "kHz", "кГц")
        return join("%s %s" % (what, freq), "" if pn in val else pn), note, pn, not pn
    if k == "X":
        m = re.search(r"_(\d+)x(\d+)(?:-\d+MP)?_P([\d.]+)mm", fp)
        dim = "%s×%d, шаг %s мм" % (m.group(1), int(m.group(2)), m.group(3).replace(".", ",")) if m else ""
        generic = bool(re.match(r"(Conn|USB|IDC|PLS|PBS|PLD|PBD|CWF|WF|Screw)[_-]", val))
        return join(val, "" if pn in val else pn, "" if pn else dim), note, pn or ("" if generic else val), generic and not pn
    # остальное: номинал и есть тип детали
    if pn and pn.lower() not in val.lower() and val.lower() not in pn.lower():
        return "%s, %s" % (val, pn), note, pn, False
    return (pn if pn and val.lower() in pn.lower() else val), note, pn or val, False


class Item:
    def __init__(self, comp, name, pn, unclear):
        self.prefix, self.dnp = split_ref(comp.ref)[0], comp.dnp
        self.name, self.pn, self.unclear = name, pn, unclear
        self.mfr = re.sub("\\s*\\([^)]*[　-鿿][^)]*\\)", "", field(comp.fields, "mfr"))     # без иероглифов LCSC
        self.lcsc, self.package = field(comp.fields, "lcsc"), package(comp.footprint)
        self.refs, self.notes = [], []


def group(components):
    """Одинаковые детали -> одна позиция. Порядок: по группам обозначений, внутри — по первому обозначению."""
    items = {}
    for c in sorted(components, key=lambda c: (split_ref(c.ref), c.ref)):
        name, note, pn, unclear = describe(c)
        key = (split_ref(c.ref)[0], name, pn, size(c.footprint), c.dnp)
        if key not in items:
            items[key] = Item(c, name, pn, unclear)
        it = items[key]
        it.refs.append(c.ref)
        it.lcsc = it.lcsc or field(c.fields, "lcsc")
        if note:
            it.notes.append((c.ref, note))
    return list(items.values())


def ranges(refs):
    """['C1','C3','C4','C5'] -> ['C1', 'C3…C5']"""
    out, i = [], 0
    while i < len(refs):
        j = i
        while j + 1 < len(refs) and split_ref(refs[j + 1]) == (split_ref(refs[j])[0], split_ref(refs[j])[1] + 1):
            j += 1
        out += ["%s…%s" % (refs[i], refs[j])] if j - i >= 2 else refs[i:j + 1]
        i = j + 1
    return out
