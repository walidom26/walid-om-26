from pathlib import Path
root=Path(__file__).resolve().parents[1]
s=(root/'scripts/systems/api_client.gd').read_text()
for method in ('fetch_v27_faction_tasks','claim_v27_faction_task','complete_v27_faction_task','review_v27_faction_task'):
    assert f'func {method}(' in s,method
main=(root/'scripts/main.gd').read_text()
assert 'الدليل المطلوب قبل إرسال التقرير' in main
assert 'تم تسجيل الدليل الخادمي' in main
for faction in ('police','army','republican_guard','ems','government','mechanic','taxi','media','gang'):
    assert f'"{faction}"' in s
print('PASS: Godot REST bridge exposes faction task list/claim/complete/review, evidence status UI and all nine faction facility IDs')
