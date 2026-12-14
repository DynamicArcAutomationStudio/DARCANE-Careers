"""Maps free-text job locations to countries (best effort, offline). Edit GEO to add aliases / cities."""
import re

US_STATES = ("alabama alaska arizona arkansas california colorado connecticut delaware florida georgia hawaii idaho illinois indiana iowa kansas "
             "kentucky louisiana maine maryland massachusetts michigan minnesota mississippi missouri montana nebraska nevada new hampshire "
             "new jersey new mexico new york north carolina north dakota ohio oklahoma oregon pennsylvania rhode island south carolina south dakota "
             "tennessee texas utah vermont virginia washington dc west virginia wisconsin wyoming").replace("new hampshire", "new hampshire")
# country -> aliases and cities (lowercase). ISO2 codes are only used where they cannot be mistaken for a US state.
GEO = {
 "United States": dict(names="united states|usa|u.s.a|u.s.|us-remote|états-unis|etats-unis|californie", cities="redwood city|milpitas|new york|nyc|chicago|houston|dallas|irving|plano|austin|atlanta|boston|seattle|san francisco|sunnyvale|san jose|santa clara|palo alto|los angeles|irvine|phoenix|denver|boulder|charlotte|jacksonville|tampa|miami|pittsburgh|philadelphia|detroit|minneapolis|columbus|raleigh|reston|mclean|burlington|waukegan|redmond|menlo park|mountain view|san diego|salt lake|nashville|st. louis|kansas city|cincinnati|cleveland|baltimore|richmond|brooklyn|stamford|jersey city|newark|wilmington|el segundo|rancho cucamonga|springfield|columbia|south bend|la porte|albany|portland", iso="", extra=US_STATES),
 "Canada": dict(names="canada", cities="toronto|mississauga|vancouver|montreal|ottawa|calgary|edmonton|winnipeg|halifax|quebec|ontario|alberta|british columbia|waterloo|markham|brampton", iso="CAN"),
 "United Kingdom": dict(names="united kingdom|uk|england|scotland|wales|northern ireland|great britain|britain", cities="london|manchester|birmingham|leeds|glasgow|edinburgh|belfast|bristol|cardiff|reading|sheffield|newcastle|liverpool|cambridge|oxford|milton keynes|leatherhead|gb", iso="GB|UK"),
 "Ireland": dict(names="ireland|republic of ireland", cities="dublin|cork|galway|limerick|leixlip|kildare", iso="IE"),
 "Netherlands": dict(names="netherlands|the netherlands|holland", cities="amsterdam|rotterdam|utrecht|the hague|eindhoven|den haag", iso="NL"),
 "Germany": dict(names="germany|deutschland|bundesweit", cities="berlin|munich|münchen|frankfurt|hamburg|cologne|köln|stuttgart|düsseldorf|dusseldorf|leipzig|nuremberg|bonn", iso=""),
 "Switzerland": dict(names="switzerland|schweiz|suisse", cities="zurich|zürich|geneva|basel|bern|lausanne|zug|lugano", iso="CH"),
 "Austria": dict(names="austria|österreich", cities="vienna|wien|graz|linz|salzburg", iso="AT"),
 "Belgium": dict(names="belgium|belgique|vlaanderen", cities="brussels|antwerp|ghent|machelen|leuven|liège|liege", iso="BE"),
 "Luxembourg": dict(names="luxembourg", cities="luxembourg city|esch", iso="LU"),
 "Denmark": dict(names="denmark", cities="copenhagen|aarhus|odense|aalborg|ballerup", iso="DK"),
 "Norway": dict(names="norway", cities="oslo|bergen|stavanger|trondheim", iso="NO"),
 "Sweden": dict(names="sweden", cities="stockholm|gothenburg|göteborg|malmö|malmo|uppsala|kista|lund", iso="SE"),
 "Finland": dict(names="finland", cities="helsinki|espoo|tampere|oulu|turku|vantaa", iso="FI"),
 "Iceland": dict(names="iceland", cities="reykjavik", iso="IS"),
 "Portugal": dict(names="portugal", cities="lisbon|porto|braga|coimbra|lisboa", iso="PT"),
 "Spain": dict(names="spain|españa|espana", cities="madrid|barcelona|valencia|seville|sevilla|malaga|bilbao", iso="ES"),
 "France": dict(names="france", cities="paris|lyon|marseille|toulouse|lille|nantes|bordeaux|strasbourg|sophia antipolis", iso="FR"),
 "New Zealand": dict(names="new zealand", cities="auckland|wellington|christchurch|hamilton|dunedin", iso="NZ"),
 "Australia": dict(names="australia", cities="sydney|melbourne|brisbane|perth|adelaide|canberra|gold coast", iso="AU"),
 "Singapore": dict(names="singapore", cities="", iso="SG"),
 "Japan": dict(names="japan", cities="tokyo|osaka|yokohama|nagoya|kyoto|fukuoka", iso="JP"),
 "Poland": dict(names="poland|polska", cities="warsaw|krakow|kraków|wroclaw|wrocław|gdansk|gdańsk|poznan|katowice|łódź|lodz", iso="PL"),
 "Czechia": dict(names="czechia|czech republic", cities="prague|praha|brno|ostrava", iso="CZ"),
 "Estonia": dict(names="estonia", cities="tallinn|tartu", iso="EE"),
 "Lithuania": dict(names="lithuania", cities="vilnius|kaunas", iso="LT"),
 "Latvia": dict(names="latvia", cities="riga", iso="LV"),
 "Italy": dict(names="italy|italia", cities="milan|milano|rome|roma|turin|torino|bologna|naples|florence", iso="IT"),
 "Thailand": dict(names="thailand", cities="bangkok|chiang mai|phuket|pattaya|bk1", iso="TH"),
 # --- usual exclusions
 "India": dict(names="india|inde", cities="bengaluru|bangalore|mumbai|gurgaon|gurugram|hyderabad|pune|chennai|noida|delhi|kolkata|kochi|ahmedabad|jaipur|coimbatore|karnataka|karnātaka|maharashtra|haryana|telangana|tamil nadu|chandigarh|nagpur|indore|thiruvananthapuram|mohali", iso=""),
 "China": dict(names="china|prc|hong kong", cities="beijing|shanghai|shenzhen|guangzhou|chengdu|hangzhou|dalian|wuhan|macau", iso="CN|HK"),
 "Taiwan": dict(names="taiwan", cities="taipei|hsinchu|kaohsiung|taichung", iso="TW"),
 "Brazil": dict(names="brazil|brasil", cities="sao paulo|são paulo|rio de janeiro|brasilia|belo horizonte|curitiba|porto alegre|campinas|recife", iso="BR"),
 "Mexico": dict(names="mexico|méxico", cities="mexico city|guadalajara|monterrey|jalisco|querétaro|queretaro|tijuana|puebla", iso="MX"),
 "Colombia": dict(names="colombia", cities="bogota|bogotá|medellin|medellín|cali|barranquilla", iso=""),
 "South Africa": dict(names="south africa", cities="johannesburg|cape town|pretoria|durban|sandton|centurion", iso="ZA"),
 "Vietnam": dict(names="vietnam|viet nam", cities="hanoi|ho chi minh|saigon|da nang", iso="VN"),
 "Indonesia": dict(names="indonesia", cities="jakarta|bandung|surabaya|bali", iso=""),
 "Pakistan": dict(names="pakistan", cities="karachi|lahore|islamabad", iso="PK"),
 "Bangladesh": dict(names="bangladesh", cities="dhaka|chittagong", iso="BD"),
 "Russia": dict(names="russia", cities="moscow|st. petersburg|saint petersburg", iso="RU"),
 "Saudi Arabia": dict(names="saudi arabia|saudi|ksa", cities="riyadh|jeddah|dammam|khobar|neom", iso="SA"),
 "United Arab Emirates": dict(names="united arab emirates|uae", cities="dubai|abu dhabi|sharjah", iso="AE"),
 "Qatar": dict(names="qatar", cities="doha", iso="QA"),
 "Kuwait": dict(names="kuwait", cities="", iso="KW"),
 "Bahrain": dict(names="bahrain", cities="manama", iso="BH"),

 "Malaysia": dict(names="malaysia", cities="kuala lumpur|penang|johor|cyberjaya|selangor|petaling jaya", iso="MY"),
 "Philippines": dict(names="philippines", cities="manila|pasay|makati|taguig|cebu|quezon city|pasig|mandaluyong", iso="PH"),
 "South Korea": dict(names="south korea|korea", cities="seoul|busan", iso="KR"),
 "Hungary": dict(names="hungary", cities="budapest", iso="HU"),
 "Romania": dict(names="romania", cities="bucharest|cluj|iasi|timisoara", iso="RO"),
 "Bulgaria": dict(names="bulgaria", cities="sofia|plovdiv", iso="BG"),
 "Greece": dict(names="greece", cities="athens|thessaloniki", iso="GR"),
 "Turkey": dict(names="turkey|türkiye|turkiye", cities="istanbul|ankara|izmir", iso="TR"),
 "Israel": dict(names="israel", cities="tel aviv|jerusalem|haifa", iso=""),
 "Slovakia": dict(names="slovakia", cities="bratislava|kosice", iso="SK"),
 "Slovenia": dict(names="slovenia", cities="ljubljana", iso="SI"),
 "Croatia": dict(names="croatia", cities="zagreb", iso="HR"),
 "Serbia": dict(names="serbia", cities="belgrade", iso="RS"),
 "Argentina": dict(names="argentina", cities="buenos aires|cordoba", iso=""),
 "Chile": dict(names="chile", cities="santiago", iso="CL"),
 "Peru": dict(names="peru|perú", cities="lima", iso="PE"),
 "Panama": dict(names="panama|panamá", cities="panama city", iso=""),
 "Costa Rica": dict(names="costa rica", cities="san josé|san jose cr|heredia", iso="CR"),
 "Puerto Rico": dict(names="puerto rico", cities="san juan", iso="PR"),
 "Egypt": dict(names="egypt", cities="cairo", iso="EG"),
 "Morocco": dict(names="morocco", cities="casablanca|rabat", iso=""),
 "Nigeria": dict(names="nigeria", cities="lagos|abuja", iso="NG"),
 "Kenya": dict(names="kenya", cities="nairobi", iso="KE"),
 "Tunisia": dict(names="tunisia", cities="tunis", iso=""),
 "Ukraine": dict(names="ukraine", cities="kyiv|kiev|lviv", iso="UA"),
 "Cyprus": dict(names="cyprus", cities="nicosia|limassol", iso="CY"),
 "Malta": dict(names="malta", cities="valletta", iso=""),
 "Sri Lanka": dict(names="sri lanka", cities="colombo", iso="LK"),
 "Cambodia": dict(names="cambodia", cities="phnom penh", iso="KH"),
 "Oman": dict(names="oman", cities="muscat", iso=""),
}


def _alt(items):
    items = sorted({i for i in items if i}, key=len, reverse=True)
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(re.escape(i) for i in items) + r")(?![a-z0-9])") if items else None


_NAME = {c: _alt(v["names"].split("|")) for c, v in GEO.items()}
_PLACE = {c: _alt(v["cities"].split("|") + (v.get("extra", "").split() if False else [])) for c, v in GEO.items()}
_US_STATE_RE = _alt([s for s in re.split(r"\s(?=(?:alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|florida|georgia|hawaii|idaho|illinois|indiana|iowa|kansas|kentucky|louisiana|maine|maryland|massachusetts|michigan|minnesota|mississippi|missouri|montana|nebraska|nevada|new hampshire|new jersey|new mexico|new york|north carolina|north dakota|ohio|oklahoma|oregon|pennsylvania|rhode island|south carolina|south dakota|tennessee|texas|utah|vermont|virginia|washington|west virginia|wisconsin|wyoming)\b)", GEO["United States"]["extra"])] + ["new york", "new jersey", "north carolina", "south carolina", "new hampshire", "new mexico", "rhode island", "west virginia", "north dakota", "south dakota"])
_ISO = {c: re.compile(r"(?:,|-|\s)\s*(?:%s)\s*(?:$|[,;])" % v["iso"]) for c, v in GEO.items() if v["iso"]}
_STATE_CODE = re.compile(r",\s*(?:AL|AK|AZ|AR|CO|CT|FL|HI|IA|ID|KS|KY|LA|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY|DC)\s*(?:$|[,;])")


def countries(loc):
    """Set of countries named in a location string ('' -> empty set)."""
    raw = loc or ""
    low = raw.lower()
    found = set()
    for c in GEO:
        if (_NAME[c] and _NAME[c].search(low)) or (_PLACE[c] and _PLACE[c].search(low)):
            found.add(c)
    if "United States" not in found and (_US_STATE_RE.search(low) or _STATE_CODE.search(raw)):
        found.add("United States")
    for c, r in _ISO.items():
        if r.search(raw):
            found.add(c)
    if "Georgia" in low and "United States" not in found and "atlanta" not in low:
        pass
    return found


# ---- regions (your scheme: NAM = US/Canada only; LATAM = rest of the Americas) -------------------------
_NAM = {"United States", "Canada"}
_LATAM = {"Mexico", "Colombia", "Brazil", "Argentina", "Chile", "Peru", "Panama", "Costa Rica", "Puerto Rico"}
_ASPAC = {"Singapore", "Japan", "India", "China", "Taiwan", "Australia", "New Zealand", "Thailand", "Vietnam", "Indonesia", "Pakistan",
          "Bangladesh", "Malaysia", "Philippines", "South Korea", "Sri Lanka", "Cambodia"}


def region_of(country):
    if country in _NAM:
        return "NAM"
    if country in _LATAM:
        return "LATAM"
    if country in _ASPAC:
        return "ASPAC"
    return "EMEA" if country in GEO else ""


_REGION_WORDS = [("NAM", r"north america|\bnam\b"), ("LATAM", r"latin america|\blatam\b"), ("ASPAC", r"asia[- ]pacific|\bapac\b|\baspac\b|\basia\b"),
                 ("EMEA", r"\bemea\b|\beurope\b|middle east|\bafrica\b")]
_NOISE = re.compile(r"^(remote|home[- ]?based|hybrid|on-?site|global|worldwide|anywhere|multiple|various|n/?a|nationwide|virtual|flexible)\b", re.I)
_STATE_SET = {s for s in US_STATES.split()}
_REG_NAMES = re.compile(r"^(emea|apac|aspac|latam|nam|americas?|europe|asia|africa|middle east|north america|latin america|asia pacific)$", re.I)


def place_info(loc):
    """Location text -> {'region','country','city'}; each is a single value, 'Multiple', or ''."""
    text = re.sub(r"\[[A-Za-z_]+\]", "", loc or "").strip()
    segs = [s.strip() for s in re.split(r"[;|\n]| / ", text) if s.strip()] or []
    seen = []
    for s in segs:
        cs = sorted(countries(s))
        country = cs[0] if cs else ""
        region = region_of(country) if country else ""
        if not region:
            for r, rx in _REGION_WORDS:
                if re.search(rx, s, re.I):
                    region = r
                    break
        first = s.split(",")[0].strip(" -")
        first = re.sub(r"^(remote|home[- ]?based|hybrid)\s*[-:]\s*", "", first, flags=re.I).strip()
        city = ""
        w = first.split()
        if len(w) % 2 == 0 and w[:len(w)//2] == w[len(w)//2:]:      # "Singapore  Singapore" -> "Singapore"
            first = " ".join(w[:len(w)//2])
        low = first.lower()
        if first and not _NOISE.match(first) and not _REG_NAMES.match(first) and len(first) < 40 and low not in _STATE_SET:
            is_country = any(_NAME[c] and _NAME[c].fullmatch(low) for c in GEO)
            if not is_country:
                city = first.title() if first.islower() or first.isupper() else first
            else:                                      # "United States, Washington, Quincy" style: the city comes last
                parts = [p.strip() for p in s.split(",")]
                last = parts[-1] if len(parts) > 2 else ""
                if last and last.lower() not in _STATE_SET and not _REG_NAMES.match(last):
                    city = last
        key = (region, country, city)
        if key not in seen and any(key):
            seen.append(key)
    seen = [(r, c, (ci or (c if c in ("Singapore", "Luxembourg") else ""))) for r, c, ci in seen]
    if not seen:
        return {"region": "", "country": "", "city": ""}

    def pick(i):
        vals = {k[i] for k in seen if k[i]}
        return "Multiple" if len(vals) > 1 else (next(iter(vals)) if vals else "")
    return {"region": pick(0), "country": pick(1), "city": pick(2)}
