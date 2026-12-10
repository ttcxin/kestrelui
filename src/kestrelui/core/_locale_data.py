"""Calendar labels and patterns for the built-in locale table."""

from ._datetime_format import ENGLISH


def _labels(months, short_months, days, short_days, am="AM", pm="PM"):
    return (*map(lambda text: tuple(text.split("|")), (months, short_months, days, short_days)), am, pm)


def _numbered(month_suffix, days, short_days, am, pm):
    months = "|".join(f"{i}{month_suffix}" for i in range(1, 13))
    return _labels(months, months, days, short_days, am, pm)


LABELS = {
    "en": ENGLISH,
    "de": _labels("Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember",
                  "Jan.|Feb.|März|Apr.|Mai|Juni|Juli|Aug.|Sept.|Okt.|Nov.|Dez.",
                  "Montag|Dienstag|Mittwoch|Donnerstag|Freitag|Samstag|Sonntag", "Mo.|Di.|Mi.|Do.|Fr.|Sa.|So."),
    "fr": _labels("janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre",
                  "janv.|févr.|mars|avr.|mai|juin|juil.|août|sept.|oct.|nov.|déc.",
                  "lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche", "lun.|mar.|mer.|jeu.|ven.|sam.|dim."),
    "es": _labels("enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre",
                  "ene|feb|mar|abr|may|jun|jul|ago|sept|oct|nov|dic",
                  "lunes|martes|miércoles|jueves|viernes|sábado|domingo", "lun|mar|mié|jue|vie|sáb|dom", "a. m.", "p. m."),
    "sv": _labels("januari|februari|mars|april|maj|juni|juli|augusti|september|oktober|november|december",
                  "jan.|feb.|mars|apr.|maj|juni|juli|aug.|sep.|okt.|nov.|dec.",
                  "måndag|tisdag|onsdag|torsdag|fredag|lördag|söndag", "mån|tis|ons|tors|fre|lör|sön"),
    "it": _labels("gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre",
                  "gen|feb|mar|apr|mag|giu|lug|ago|set|ott|nov|dic",
                  "lunedì|martedì|mercoledì|giovedì|venerdì|sabato|domenica", "lun|mar|mer|gio|ven|sab|dom"),
    "pt": _labels("janeiro|fevereiro|março|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro",
                  "jan.|fev.|mar.|abr.|mai.|jun.|jul.|ago.|set.|out.|nov.|dez.",
                  "segunda-feira|terça-feira|quarta-feira|quinta-feira|sexta-feira|sábado|domingo",
                  "seg.|ter.|qua.|qui.|sex.|sáb.|dom."),
    "ru": _labels("января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря",
                  "янв.|февр.|мар.|апр.|мая|июн.|июл.|авг.|сент.|окт.|нояб.|дек.",
                  "понедельник|вторник|среда|четверг|пятница|суббота|воскресенье", "пн|вт|ср|чт|пт|сб|вс"),
    "ja": _numbered("月", "月曜日|火曜日|水曜日|木曜日|金曜日|土曜日|日曜日", "月|火|水|木|金|土|日", "午前", "午後"),
    "zh": _labels("一月|二月|三月|四月|五月|六月|七月|八月|九月|十月|十一月|十二月",
                  "1月|2月|3月|4月|5月|6月|7月|8月|9月|10月|11月|12月",
                  "星期一|星期二|星期三|星期四|星期五|星期六|星期日", "周一|周二|周三|周四|周五|周六|周日", "上午", "下午"),
    "ko": _numbered("월", "월요일|화요일|수요일|목요일|금요일|토요일|일요일", "월|화|수|목|금|토|일", "오전", "오후"),
    "ar": _labels("يناير|فبراير|مارس|أبريل|مايو|يونيو|يوليو|أغسطس|سبتمبر|أكتوبر|نوفمبر|ديسمبر",
                  "يناير|فبراير|مارس|أبريل|مايو|يونيو|يوليو|أغسطس|سبتمبر|أكتوبر|نوفمبر|ديسمبر",
                  "الاثنين|الثلاثاء|الأربعاء|الخميس|الجمعة|السبت|الأحد",
                  "الاثنين|الثلاثاء|الأربعاء|الخميس|الجمعة|السبت|الأحد", "ص", "م"),
    "he": _labels("ינואר|פברואר|מרץ|אפריל|מאי|יוני|יולי|אוגוסט|ספטמבר|אוקטובר|נובמבר|דצמבר",
                  "ינו׳|פבר׳|מרץ|אפר׳|מאי|יוני|יולי|אוג׳|ספט׳|אוק׳|נוב׳|דצמ׳",
                  "יום שני|יום שלישי|יום רביעי|יום חמישי|יום שישי|יום שבת|יום ראשון", "ב׳|ג׳|ד׳|ה׳|ו׳|ש׳|א׳"),
    "hi": _labels("जनवरी|फ़रवरी|मार्च|अप्रैल|मई|जून|जुलाई|अगस्त|सितंबर|अक्टूबर|नवंबर|दिसंबर",
                  "जन॰|फ़र॰|मार्च|अप्रैल|मई|जून|जुल॰|अग॰|सित॰|अक्तू॰|नव॰|दिस॰",
                  "सोमवार|मंगलवार|बुधवार|गुरुवार|शुक्रवार|शनिवार|रविवार", "सोम|मंगल|बुध|गुरु|शुक्र|शनि|रवि"),
}

# Each row gives identifiers, native labels, number punctuation, and short/long dates.
LOCALES = {
    "C": ("C", "AnyCountry", "AnyScript", "", "", ".", ",", "d MMM yyyy", "dddd, d MMMM yyyy"),
    "en_US": ("English", "UnitedStates", "LatinScript", "American English", "United States", ".", ",",
              "M/d/yy", "dddd, MMMM d, yyyy"),
    "en_GB": ("English", "UnitedKingdom", "LatinScript", "British English", "United Kingdom", ".", ",",
              "dd/MM/yyyy", "dddd, d MMMM yyyy"),
    "de_DE": ("German", "Germany", "LatinScript", "Deutsch", "Deutschland", ",", ".", "dd.MM.yy", "dddd, d. MMMM yyyy"),
    "fr_FR": ("French", "France", "LatinScript", "français", "France", ",", "\u202f", "dd/MM/yyyy", "dddd d MMMM yyyy"),
    "es_ES": ("Spanish", "Spain", "LatinScript", "español", "España", ",", ".", "d/M/yy", "dddd, d 'de' MMMM 'de' yyyy"),
    "sv_SE": ("Swedish", "Sweden", "LatinScript", "svenska", "Sverige", ",", "\u00a0",
              "yyyy-MM-dd", "dddd d MMMM yyyy"),
    "it_IT": ("Italian", "Italy", "LatinScript", "italiano", "Italia", ",", ".", "dd/MM/yy", "dddd d MMMM yyyy"),
    "pt_BR": ("Portuguese", "Brazil", "LatinScript", "português", "Brasil", ",", ".",
              "dd/MM/yyyy", "dddd, d 'de' MMMM 'de' yyyy"),
    "ru_RU": ("Russian", "Russia", "CyrillicScript", "русский", "Россия", ",", "\u00a0",
              "dd.MM.yyyy", "dddd, d MMMM yyyy 'г.'"),
    "ja_JP": ("Japanese", "Japan", "JapaneseScript", "日本語", "日本", ".", ",", "yyyy/MM/dd", "yyyy年M月d日dddd"),
    "zh_CN": ("Chinese", "China", "SimplifiedHanScript", "简体中文", "中国", ".", ",", "yyyy/M/d", "yyyy年M月d日dddd"),
    "zh_TW": ("Chinese", "Taiwan", "TraditionalHanScript", "繁體中文", "台灣", ".", ",", "yyyy/M/d", "yyyy年M月d日dddd"),
    "ko_KR": ("Korean", "SouthKorea", "KoreanScript", "한국어", "대한민국", ".", ",", "yy. M. d.", "yyyy년 M월 d일 dddd"),
    "ar_EG": ("Arabic", "Egypt", "ArabicScript", "العربية", "مصر", "٫", "٬", "d\u200f/M\u200f/yyyy", "dddd، d MMMM yyyy"),
    "he_IL": ("Hebrew", "Israel", "HebrewScript", "עברית", "ישראל", ".", ",", "d.M.yyyy", "dddd, d בMMMM yyyy"),
    "hi_IN": ("Hindi", "India", "DevanagariScript", "हिन्दी", "भारत", ".", ",", "d/M/yy", "dddd, d MMMM yyyy"),
}

TIME_PATTERNS = {
    "en_US": ("h:mm AP", "h:mm:ss AP t"),
    "zh_TW": ("AP h:mm", "AP h:mm:ss t"),
    "ko_KR": ("AP h:mm", "AP h:mm:ss t"),
    "ar_EG": ("h:mm AP", "h:mm:ss AP t"),
    "hi_IN": ("h:mm AP", "h:mm:ss AP t"),
    "C": ("HH:mm:ss", "HH:mm:ss t"),
}
