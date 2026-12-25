extends RefCounted
class_name WiseFactionUniformRegistry
## Client presentation registry. Membership, rank, unit and duty state are server-issued.
## This registry only translates that trusted profile into a consistent visual uniform.

const FACTION_STYLE := {
    "police": {"label":"شرطة المدينة", "base":Color("#172d45"), "gear":Color("#101c29"), "accent":Color("#d5b25d"), "head":"cap", "vest":false, "emblem":"POLICE"},
    "army": {"label":"الجيش", "base":Color("#4b5a3b"), "gear":Color("#263326"), "accent":Color("#c2a75a"), "head":"helmet", "vest":true, "emblem":"ARMY"},
    "ems": {"label":"الإسعاف", "base":Color("#e9e9e3"), "gear":Color("#c92f3e"), "accent":Color("#1677a8"), "head":"cap", "vest":false, "emblem":"EMS"},
    "republican_guard": {"label":"الحرس الجمهوري", "base":Color("#243652"), "gear":Color("#17243a"), "accent":Color("#d7b75d"), "head":"beret", "vest":false, "emblem":"GUARD"}
}

const UNIT_PROFILE := {
    "police": {"general":"patrol", "patrol":"patrol", "traffic":"traffic", "investigations":"plainclothes", "fto":"training", "swat":"operations", "ufs":"operations"},
    "army": {"general":"garrison", "infantry":"field", "training":"training", "base_security":"security", "logistics":"logistics", "operations":"operations"},
    "ems": {"general":"clinical", "ambulance":"ambulance", "emergency":"emergency", "triage":"triage", "medical_center":"clinical", "transport":"transport"},
    "republican_guard": {"general":"duty", "personal_protection":"close_protection", "government_protection":"government_protection", "convoy":"convoy", "ceremonial":"ceremonial", "operations":"operations", "heavy_vehicles":"heavy_vehicles"}
}

const RANK_TITLES := {
"police": ["متدرب", "طالب شرطة", "ضابط شرطة أول", "ضابط شرطة ثانٍ", "عريف", "رقيب", "رقيب أول", "ملازم", "نقيب", "لواء", "قائد قطاع / آمر عام", "نائب رئيس الشرطة الثاني", "نائب رئيس الشرطة الأول", "رئيس الشرطة"],
        "army": ["مجند", "جندي", "جندي أول", "أخصائي", "عريف", "رقيب", "رقيب أول", "ملازم", "نقيب", "لواء", "فريق", "نائب القائد العام الثاني", "نائب القائد العام الأول", "القائد العام / جنرال"],
    "republican_guard": ["مجند", "جندي", "جندي أول", "أخصائي", "عريف", "رقيب", "رقيب أول", "ملازم", "نقيب", "لواء", "قائد قطاع / آمر حرس", "نائب قائد الحرس الجمهوري الثاني", "نائب قائد الحرس الجمهوري الأول", "قائد الحرس الجمهوري"],
    "ems": ["ممرض", "مسعف", "مسعف أول", "فني طبي", "طبيب متدرب", "طبيب مقيم", "طبيب", "طبيب أول", "أخصائي / جراح", "استشاري أول", "كبير الجراحين / رئيس قسم", "نائب كبير الأطباء الثاني", "نائب كبير الأطباء الأول", "كبير الأطباء"]
}

const PROFILE_STYLE := {
    "police": {
        "patrol":{"base":Color("#172d45"),"gear":Color("#101c29"),"accent":Color("#d5b25d"),"head":"cap","vest":false},
        "traffic":{"base":Color("#172d45"),"gear":Color("#172b3b"),"accent":Color("#e2bd55"),"head":"cap","vest":true},
        "plainclothes":{"base":Color("#29323a"),"gear":Color("#171f27"),"accent":Color("#c6ad70"),"head":"none","vest":false},
        "training":{"base":Color("#24374c"),"gear":Color("#152638"),"accent":Color("#b9c5d0"),"head":"cap","vest":true},
        "training_ready":{"base":Color("#1b3045"),"gear":Color("#101e2b"),"accent":Color("#e0c16d"),"head":"cap","vest":true},
        "operations":{"base":Color("#172331"),"gear":Color("#0d1722"),"accent":Color("#d0b66c"),"head":"helmet","vest":true}
    },
    "army": {
        "field":{"base":Color("#596344"),"gear":Color("#303a2c"),"accent":Color("#c7b16b"),"head":"helmet","vest":true},
        "operations":{"base":Color("#303c32"),"gear":Color("#18231f"),"accent":Color("#d0b66c"),"head":"helmet","vest":true},
        "security":{"base":Color("#354a35"),"gear":Color("#1d2d24"),"accent":Color("#c6a95d"),"head":"beret","vest":true},
        "garrison":{"base":Color("#4b5a3b"),"gear":Color("#263326"),"accent":Color("#c2a75a"),"head":"beret","vest":false},
        "training":{"base":Color("#526044"),"gear":Color("#2c382c"),"accent":Color("#bba45e"),"head":"cap","vest":false},
        "training_ready":{"base":Color("#43543a"),"gear":Color("#202f26"),"accent":Color("#e0c36e"),"head":"helmet","vest":true},
        "logistics":{"base":Color("#6b6042"),"gear":Color("#373629"),"accent":Color("#c2a75a"),"head":"cap","vest":false}
    },
    "republican_guard": {
        "training":{"base":Color("#35445a"),"gear":Color("#17263a"),"accent":Color("#aab7c7"),"head":"beret","vest":true},
        "training_ready":{"base":Color("#172b46"),"gear":Color("#0d1a2b"),"accent":Color("#e0c36e"),"head":"beret","vest":true},
        "ceremonial":{"base":Color("#17263e"),"gear":Color("#101a2b"),"accent":Color("#e0c36e"),"head":"beret","vest":false},
        "close_protection":{"base":Color("#202b3b"),"gear":Color("#101923"),"accent":Color("#c7aa5e"),"head":"beret","vest":true},
        "government_protection":{"base":Color("#243652"),"gear":Color("#17243a"),"accent":Color("#d7b75d"),"head":"beret","vest":false},
        "convoy":{"base":Color("#29374a"),"gear":Color("#151f2d"),"accent":Color("#d2b76a"),"head":"helmet","vest":true},
        "operations":{"base":Color("#273b39"),"gear":Color("#142521"),"accent":Color("#d2b76a"),"head":"helmet","vest":true},
        "heavy_vehicles":{"base":Color("#3d493c"),"gear":Color("#202b25"),"accent":Color("#c7ad62"),"head":"helmet","vest":true},
        "duty":{"base":Color("#243652"),"gear":Color("#17243a"),"accent":Color("#d7b75d"),"head":"beret","vest":false}
    },
    "ems": {
        "training":{"base":Color("#f0eee7"),"gear":Color("#b72f3b"),"accent":Color("#1677a8"),"head":"cap","vest":false},
        "training_ready":{"base":Color("#e4e9e8"),"gear":Color("#a52334"),"accent":Color("#d5b45f"),"head":"cap","vest":true},
        "ambulance":{"base":Color("#e5e9e6"),"gear":Color("#b72f3b"),"accent":Color("#1677a8"),"head":"cap","vest":true},
        "emergency":{"base":Color("#f0eee6"),"gear":Color("#c42e3b"),"accent":Color("#1680ae"),"head":"cap","vest":true},
        "triage":{"base":Color("#e8e9e4"),"gear":Color("#a72e38"),"accent":Color("#176f9d"),"head":"cap","vest":false},
        "transport":{"base":Color("#d9e0df"),"gear":Color("#a72e38"),"accent":Color("#1677a8"),"head":"cap","vest":true},
        "clinical":{"base":Color("#e9e9e3"),"gear":Color("#c92f3e"),"accent":Color("#1677a8"),"head":"cap","vest":false}
    }
}

static func normalize_faction(value: String) -> String:
    var faction := value.strip_edges().to_lower()
    if faction in ["شرطة", "police department"]: return "police"
    if faction in ["الجيش", "army"]: return "army"
    if faction in ["الحرس الجمهوري", "republican guard", "guard"]: return "republican_guard"
    if faction in ["الإسعاف", "ems", "medical"]: return "ems"
    return faction

static func rank_title_for(faction: String, rank: int) -> String:
    var titles: Array = RANK_TITLES.get(faction, RANK_TITLES["army"])
    return str(titles[clampi(rank, 0, titles.size() - 1)])

static func resolve(data: Dictionary) -> Dictionary:
    var faction := normalize_faction(str(data.get("faction_id", data.get("faction", "civilian"))))
    var on_duty := bool(data.get("on_duty", data.get("faction_on_duty", false)))
    var on_leave := bool(data.get("on_leave", data.get("faction_on_leave", false)))
    var rank := clampi(int(data.get("rank", data.get("faction_rank", 0))), 0, 13)
    var unit := str(data.get("unit_id", data.get("unit", data.get("faction_unit", "general")))).strip_edges().to_lower()
    var assignment := str(data.get("assignment", unit)).strip_edges().to_lower()
    var mission := str(data.get("mission_profile", data.get("mission", "standard"))).strip_edges().to_lower()
    if not FACTION_STYLE.has(faction) or on_leave or not on_duty:
        return {"id":"civilian", "faction_id":faction, "rank":rank, "unit_id":unit, "assignment":assignment, "mission_profile":"civilian", "on_duty":false, "on_leave":on_leave, "official":false}
    var style: Dictionary = FACTION_STYLE[faction].duplicate(true)
    var profile := str(UNIT_PROFILE.get(faction, {}).get(unit, "standard"))
    if mission != "standard": profile = mission
    var profile_style: Dictionary = PROFILE_STYLE.get(faction, {}).get(profile, {})
    for key in profile_style:
        style[key] = profile_style[key]
    var rank_style := "chevron" if rank <= 5 else ("bar" if rank <= 8 else "star")
    var rank_mark_count := rank if rank <= 5 else (rank - 5 if rank <= 8 else rank - 8)
    var id := "%s:%s:rank_%d:%s" % [faction, unit if not unit.is_empty() else "general", rank, profile]
    return {
        "id":id, "faction_id":faction, "rank":rank, "rank_title":rank_title_for(faction, rank),
        "rank_mark_style":rank_style, "rank_mark_count":rank_mark_count,
        "rank_color":Color("#e2c16d") if rank >= 9 else Color("#c5cbd0"),
        "unit_id":unit, "assignment":assignment, "mission_profile":profile,
        "on_duty":true, "on_leave":false, "official":true,
        "uniform_family":faction + "_" + profile, "label":style.label,
        "base":style.base, "gear":style.gear, "accent":style.accent,
        "head":style.head, "vest":bool(style.vest), "emblem":style.emblem
    }
