#!/usr/bin/env python3
"""Reproducible, conservative inventory of player-facing WISE CITY RP assets."""
from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parents[1]
MODEL_EXTENSIONS = {".glb", ".gltf", ".fbx"}
AUDIO_EXTENSIONS = {".wav", ".ogg", ".mp3"}
CATEGORY_PATHS = {
    # Exclude source_archive: those files are unreviewed source material, not runtime assets.
    "characters": [
        "assets/models/characters",
        "assets/models/user_pack/characters",
        "assets/models/user_pack/costa_vista_cc0/models/people",
        "assets/models/user_pack/vinish_casual_people",
    ],
    "clothing": ["assets/models/clothing"],
    "vehicles": ["assets/models/vehicles", "assets/models/catalog/vehicles"],
    "buildings": [
        "assets/models/buildings",
        "assets/models/user_pack/new_city_bundle/buildings",
        "assets/models/catalog/civic",
        "assets/models/catalog/emergency",
    ],
    "props": [
        "assets/models/props",
        "assets/models/user_pack/costa_vista_cc0/models/props",
    ],
    "interiors": [
        "assets/models/interiors",
        "assets/models/user_pack/hospital_interior",
        "assets/models/user_pack/hotel_interior",
        "assets/models/user_pack/new_city_bundle/hospital",
        "assets/models/user_pack/vinish_interior_furniture/chairs",
        "assets/models/user_pack/vinish_interior_furniture/sofas",
    ],
    "animations": ["assets/animations", "assets/models/user_pack/vinish_casual_people"],
}
AUDIO_PATHS = ["assets/audio"]
BACKEND_MAIN = ROOT / "backend/app/main.py"
CURRENCY_CATALOGS = ["data/world_catalog.json", "data/vehicles_catalog.json", "data/roleplay_catalog_v12.json"]


def release_version() -> str:
    project = (ROOT / "project.godot").read_text(encoding="utf-8")
    match = re.search(r"WISE CITY RP (V[0-9]+)", project)
    if not match:
        raise RuntimeError("Could not determine release version from project.godot")
    return match.group(1)


def collect_files(relative_paths, extensions):
    found = set()
    for relative in relative_paths:
        folder = ROOT / relative
        if folder.exists():
            found.update(
                path for path in folder.rglob("*")
                if path.is_file() and path.suffix.lower() in extensions
            )
    return sorted(found)


def inventory_entry(paths):
    return {
        "file_count": len(paths),
        "status": "present" if paths else "missing",
        "files": [str(path.relative_to(ROOT)) for path in paths],
    }


def main():
    version = release_version()
    manifest_path = ROOT / "assets/asset_manifest.json"
    backend_source = BACKEND_MAIN.read_text(encoding="utf-8")
    catalog_currencies = {path: json.loads((ROOT / path).read_text(encoding="utf-8")).get("currency") for path in CURRENCY_CATALOGS}
    canonical_currency_ok = all(value == "USD" for value in catalog_currencies.values()) and '"currency":"USD"' in backend_source.replace(" ", "")
    gold_module_path = ROOT / "backend/app/v57_economy_and_race_prizes.py"
    gold_module_source = gold_module_path.read_text(encoding="utf-8") if gold_module_path.is_file() else ""
    gold_wallet_implemented = all((
        "class GoldWallet(EconomyBase)" in gold_module_source,
        "from app.v57_economy_and_race_prizes import register_v57_economy" in backend_source,
        "register_v57_economy(app, engine, SessionLocal, current_account, admin_account, Profile, WalletTransaction)" in backend_source,
        "gold: Mapped[int]" in gold_module_source,
        '@app.get("/v57/wallet")' in gold_module_source,
        '@app.post("/v57/admin/races/city_sprint/award")' in gold_module_source,
        'wallet.gold += prize["gold"]' in gold_module_source,
        "class EconomyLedger(EconomyBase)" in gold_module_source,
        "reference: Mapped[str]" in gold_module_source,
    ))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}

    inventory = {}
    for category, paths in CATEGORY_PATHS.items():
        inventory[category] = inventory_entry(collect_files(paths, MODEL_EXTENSIONS))
    audio_files = collect_files(AUDIO_PATHS, AUDIO_EXTENSIONS)
    curated_model_paths = sorted({path for entry in inventory.values() for path in entry["files"] if Path(path).suffix.lower() in MODEL_EXTENSIONS})
    missing_import_sidecars = [relative for relative in curated_model_paths if not (ROOT / (relative + ".import")).exists()]
    inventory["audio"] = inventory_entry(audio_files)

    blockers = []
    if not canonical_currency_ok:
        blockers.append("توجد تسميات عملة غير موحدة بين الخادم وكتالوجات اللعبة؛ يجب أن تكون العملة الأساسية USD.")
    if not gold_wallet_implemented:
        blockers.append("محفظة الذهب المستقلة غير منفذة بعد؛ لا يوجد رصيد ذهب موثوق أو سجل معاملات ذهب مستقل.")
    if missing_import_sidecars:
        blockers.append(f"{len(missing_import_sidecars)} نموذجاً ضمن مسارات الأصول المختارة لا يملك ملف .import محفوظاً؛ يجب فتح المشروع في Godot والتحقق من استيرادها قبل الاعتماد.")
    if not inventory["characters"]["file_count"]:
        blockers.append("لا توجد نماذج شخصيات ضمن المسارات المعتمدة للاستخدام داخل اللعبة.")
    if not inventory["clothing"]["file_count"]:
        blockers.append("لا توجد مكتبة ملابس/معدات مستقلة مؤكدة الارتباط بهيكل الشخصية.")
    if inventory["buildings"]["file_count"] < 15:
        blockers.append("تغطية نماذج المباني الخارجية ما زالت محدودة؛ يلزم استكمال مبانٍ متنوعة وفحصها داخل Godot.")
    if not inventory["interiors"]["file_count"]:
        blockers.append("لا توجد أصول GLB للديكورات الداخلية ضمن المسارات المعتمدة.")
    if not audio_files:
        blockers.append("لا توجد ملفات صوتية في مجلد الأصول.")
    else:
        blockers.append("يلزم تدقيق ترخيص ومصدر كل ملف صوتي قبل اعتماده للإصدار الإنتاجي.")
    if inventory["vehicles"]["file_count"]:
        blockers.append("عدد ملفات المركبات لا يثبت واقعيتها أو اكتمال التصادم والمقاعد والأبواب؛ يلزم فحص بصري وتشغيلي داخل Godot.")
    blockers += [
        "لا يوجد إثبات تكامل WebRTC SFU/TURN إنتاجي؛ حالة الصوت تحتاج تحققاً تشغيلياً.",
        "لا يوجد إثبات تصدير APK واختبار لمس وأداء وحرارة وذاكرة على جهاز Android فعلي لهذه النسخة.",
        "لم تُنفذ اختبارات Godot import/runtime على هذا التدقيق.",
        "اختبارات Backend الكاملة غير مؤكدة حتى تنفذها بيئة CI بنجاح.",
    ]

    summary = {
        "vehicle_model_count": inventory["vehicles"]["file_count"],
        "building_model_count": inventory["buildings"]["file_count"],
        "character_model_count": inventory["characters"]["file_count"],
        "clothing_model_count": inventory["clothing"]["file_count"],
        "interior_model_count": inventory["interiors"]["file_count"],
        "animation_model_count": inventory["animations"]["file_count"],
        "audio_asset_count": len(audio_files),
        "curated_models_missing_import_sidecars": len(missing_import_sidecars),
    }
    report = {
        "project": "WISE CITY RP",
        "base_version": version,
        "audit_type": "static_player_facing_asset_inventory_and_release_blockers",
        "manifest_status_claim": manifest.get("current_status"),
        "inventory": inventory,
        "economy": {"canonical_currency": "USD" if canonical_currency_ok else "INCONSISTENT", "catalog_currencies": catalog_currencies, "gold_wallet": "IMPLEMENTED" if gold_wallet_implemented else "NOT_IMPLEMENTED"},
        "summary": summary,
        "import_readiness": {"missing_import_sidecar_count": len(missing_import_sidecars), "missing_paths": missing_import_sidecars},
        "production_blockers": blockers,
        "verified_tests": {
            "asset_inventory": "PASS (repository file inventory only; no visual quality claim)",
            "economy_currency_consistency": "PASS" if canonical_currency_ok else "FAIL",
            "gold_wallet": "PASS" if gold_wallet_implemented else "NOT IMPLEMENTED",
            "backend_full_suite": "NOT VERIFIED in this audit",
            "godot_import_and_runtime": "NOT RUN in this audit",
            "android_apk_and_device": "NOT RUN in this audit",
            "multiplayer_load_and_authority": "NOT VERIFIED in this audit",
        },
        "release_decision": "NOT_PRODUCTION_READY",
    }

    out_json = ROOT / f"docs/PRODUCTION_READINESS_AUDIT_{version}_AR.json"
    out_md = ROOT / f"docs/PRODUCTION_READINESS_AUDIT_{version}_AR.md"
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    labels = {
        "characters": "الشخصيات", "clothing": "الملابس والمعدات",
        "vehicles": "المركبات", "buildings": "المباني",
        "props": "العناصر", "interiors": "الديكورات الداخلية",
        "animations": "الأنيميشن", "audio": "الصوت",
    }
    lines = [
        f"# تدقيق الجاهزية الإنتاجية — {version}", "",
        "> هذا جرد ثابت للمسارات المعتمدة، وليس حكماً على الواقعية البصرية أو نجاح التشغيل داخل Godot.", "",
        "## جرد الأصول", "", "| الفئة | الملفات | الحالة |", "|---|---:|---|",
    ]
    for key, label in labels.items():
        entry = inventory[key]
        lines.append(f"| {label} | {entry['file_count']} | {'موجود' if entry['file_count'] else 'غير موجود'} |")
    lines += ["", "## موانع الإطلاق", ""] + [f"- {item}" for item in blockers]
    lines += [
        "", "## الاختبارات", "",
        "| الفحص | النتيجة |", "|---|---|",
    ]
    for key, value in report["verified_tests"].items():
        lines.append(f"| {key} | {value} |")
    lines += [
        "", "## الحكم", "",
        "**NOT_PRODUCTION_READY — غير جاهزة للإطلاق الإنتاجي.**", "",
        "الجرد لا يثبت وحده جودة النماذج أو اكتمال ربطها. يجب إكمال مراجعة التراخيص، والاستيراد، والتصادم، والأنيميشن، والإضاءة، وأداء Android قبل اعتماد الأصول.",
        "",
    ]
    out_md.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"version": version, "summary": summary, "release_decision": report["release_decision"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
