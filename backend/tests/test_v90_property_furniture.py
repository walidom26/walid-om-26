"""V90 property furniture concurrency and server-scoped access contracts."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "backend" / "app" / "main.py"
TREE = ast.parse(SOURCE.read_text(encoding="utf-8"))


def function(name: str) -> ast.FunctionDef:
    found = [node for node in TREE.body if isinstance(node, ast.FunctionDef) and node.name == name]
    assert len(found) == 1, f"Expected exactly one {name} definition"
    return found[0]


def source_for(name: str) -> str:
    source = SOURCE.read_text(encoding="utf-8")
    start = source.index(f"def {name}(")
    next_route = source.find("\n@app.", start)
    return source[start: next_route if next_route >= 0 else len(source)]


def test_furniture_placement_uses_serialized_write_and_locks_the_property():
    node = function("place_furniture")
    source = source_for("place_furniture")
    assert "Depends(serialized_write_db_dep)" in source
    assert ".with_for_update()" in source
    assert "select(func.count()).select_from(PropertyFurniture)" in source
    assert "if furniture_count>=40:" in source
    assert source.index("if furniture_count>=40:") < source.index("db.add(row)")


def test_furniture_catalog_is_bounded_to_same_server_and_authorized_accounts():
    source = source_for("list_furniture")
    assert "Account.server_id==account.server_id" in source
    assert "PropertyAccess.property_id==property_id" in source
    assert "PropertyAccess.account_id==account.id" in source
    assert "if prop.owner_account_id != account.id:" in source
    assert 'raise HTTPException(404,"Owned property not found")' in source


def test_furniture_coordinates_remain_server_validated_by_schema():
    schema = function("place_furniture")
    model_source = SOURCE.read_text(encoding="utf-8")
    start = model_source.index("class FurnitureIn")
    end = model_source.index("\nclass AppearanceIn", start)
    model = model_source[start:end]
    assert "x: float = Field(ge=-100, le=100)" in model
    assert "y: float = Field(ge=-20, le=50)" in model
    assert "z: float = Field(ge=-100, le=100)" in model
    assert "rotation: float = Field(default=0, ge=-360, le=360)" in model

def test_property_guests_renters_and_buyers_are_limited_to_the_same_server():
    guest = source_for("grant_property_access")
    assert "guest=db.get(Account,data.account_id)" in guest
    assert "guest.server_id!=account.server_id" in guest
    rent_offer = source_for("v22_offer_rent")
    assert "tenant_account=db.get(Account,data.tenant_id)" in rent_offer
    assert "tenant_account.server_id!=account.server_id" in rent_offer
    keys = source_for("v22_property_key")
    assert "guest.server_id!=account.server_id" in keys
    sale = source_for("v22_sell_property")
    assert "buyer_account.server_id!=account.server_id" in sale
    rent_accept = source_for("v22_accept_rent")
    assert "landlord_account.server_id!=account.server_id" in rent_accept
    doors = source_for("v22_list_doors")
    assert "Account.server_id == account.server_id" in doors
