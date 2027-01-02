#!/usr/bin/env python3
"""Structural validation for the original WISE CITY RP vehicle GLB pack."""
import ast, hashlib, json, unittest
from pathlib import Path
import trimesh

ROOT=Path(__file__).resolve().parents[1]
class VehicleAssetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest=json.loads((ROOT/'assets/models/vehicles/vehicle_asset_manifest.json').read_text())
        cls.records=cls.manifest['vehicles']
    def test_exactly_41_models(self):
        self.assertEqual(self.manifest['count'],41)
        self.assertEqual(len(self.records),41)
    def test_unique_ids_and_paths(self):
        ids=[r['id'] for r in self.records]
        paths=[r['path'] for r in self.records]
        self.assertEqual(len(ids),len(set(ids)))
        self.assertEqual(len(paths),len(set(paths)))
    def test_all_glbs_exist_and_parse(self):
        for r in self.records:
            p=ROOT/r['path'].replace('res://','')
            self.assertTrue(p.is_file(),r['id'])
            scene=trimesh.load(p,force='scene')
            self.assertGreater(len(scene.geometry),5,r['id'])
            self.assertGreater(sum(len(g.faces) for g in scene.geometry.values()),300,r['id'])
    def test_sedan_silhouettes_are_distinct(self):
        ids=['compact_sedan','family_sedan','luxury_sedan','police_sedan','taxi_sedan','electric_sedan']
        rec={r['id']:r for r in self.records}
        dims=[tuple(round(float(v),2) for v in rec[i]['dimensions_m']) for i in ids]
        self.assertGreaterEqual(len(set(dims)),5)
    def test_faction_fleet_assets_exist(self):
        faction_ids={'police_sedan','police_suv','swat_van','army_transport','army_suv','guard_suv','guard_armored','ems_van','fire_engine','mechanic_tow','taxi_minivan','police_interceptor','police_traffic_bike'}
        found={r['id'] for r in self.records}
        self.assertTrue(faction_ids.issubset(found))
    def test_original_and_attributed_asset_licenses_are_documented(self):
        for r in self.records:
            if str(r['license']).startswith('Original WISE CITY RP'):
                continue
            self.assertIn('source_license',r,r['id'])
            license_path=ROOT/r['source_license'].replace('res://','')
            self.assertTrue(license_path.is_file(),f'missing source license: {r["id"]}')
            license_text=license_path.read_text(encoding='utf-8')
            if 'CC0-1.0' in r['license'] or 'CC0 1.0' in r['license']:
                self.assertIn('CC0-1.0',license_text,r['id'])
                self.assertIn('creativecommons.org/publicdomain/zero/1.0/legalcode',license_text,r['id'])
            else:
                self.assertIn('CC BY 4.0',r['license'],r['id'])
                self.assertIn('vinish.dev',license_text,r['id'])
                self.assertIn('CC BY 4.0',license_text,r['id'])

    def test_matches_backend_vehicle_catalog(self):
        source=(ROOT/'backend/app/main.py').read_text(encoding='utf-8')
        tree=ast.parse(source)
        values={}
        for node in tree.body:
            if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name) and node.targets[0].id in ('VEHICLE_CATALOG','FACTION_FLEET'):
                values[node.targets[0].id]=ast.literal_eval(node.value)
        self.assertIn('VEHICLE_CATALOG',values)
        self.assertEqual(set(values['VEHICLE_CATALOG']),{r['id'] for r in self.records})
        fleet_ids={model_id for models in values['FACTION_FLEET'].values() for model_id in models}
        self.assertTrue(fleet_ids.issubset({r['id'] for r in self.records}))

    def test_matches_client_purchase_catalog(self):
        catalog=json.loads((ROOT/'data/vehicles_catalog.json').read_text(encoding='utf-8'))
        self.assertEqual({m['id'] for m in catalog['models']},{r['id'] for r in self.records})

    def test_runtime_factory_uses_distinct_high_detail_vehicle_models(self):
        source=(ROOT/'scripts/vehicle_visual_factory.gd').read_text(encoding='utf-8')
        for model_id, asset_id in {
            'compact_sedan': 'user_retro_city_car',
            'economy_hatch': 'user_hot_hatchback',
            'family_sedan': 'user_sport_sedan',
            'luxury_sedan': 'user_executive_sedan',
            'electric_sedan': 'user_electric_fastback',
            'taxi_sedan': 'user_yellow_city_cab',
            'sport_coupe': 'user_mid_engine_supercar',
            'police_sedan': 'user_police_car',
            'police_suv': 'user_police_suv',
            'sport_motorcycle': 'user_enduro_motorcycle',
            'chopper_motorcycle': 'user_chopper',
            'scooter_motorcycle': 'user_scooter',
            'moped_motorcycle': 'user_moped',
            'enduro_motorcycle': 'user_enduro_motorcycle',
            'luxury_limousine': 'user_luxury_limousine',
            'grand_tourer': 'user_grand_tourer',
            'drag_coupe': 'user_drag_coupe',
            'track_day_coupe': 'user_track_day_coupe',
            'rear_engine_sports_coupe': 'user_rear_engine_sports_coupe',
            'hypercar': 'user_hypercar',
            'spectral_gt_rs': 'user_spectral_gt_rs',
            'muscle_coupe': 'user_muscle_coupe',
            'pocket_rocket_hatch': 'user_pocket_rocket_hatch',
            'compact_crossover': 'user_compact_crossover',
            'police_interceptor': 'user_pursuit_coupe',
            'police_traffic_bike': 'user_police_motorcycle',
        }.items():
            self.assertIn(f'"{model_id}": "{asset_id}"', source)
        self.assertIn('func _resolve_user_pack_path(asset_id: String)', source)
        self.assertIn('func _calculate_visual_bounds(root: Node3D)', source)
        self.assertIn('vehicle_asset_manifest.json', source)
        mapped = ['user_retro_city_car', 'user_sport_sedan', 'user_executive_sedan',
                  'user_electric_fastback', 'user_yellow_city_cab']
        self.assertEqual(len(mapped), len(set(mapped)), 'sedan visual aliases must be unique')

    def test_premium_vehicle_aliases_have_real_distinct_assets_and_credits(self):
        user_manifest=json.loads((ROOT/'assets/models/user_pack/user_vehicle_manifest.json').read_text(encoding='utf-8'))
        records={r['id']:r for r in user_manifest['vehicles']}
        aliases=['user_retro_city_car','user_hot_hatchback','user_sport_sedan','user_executive_sedan',
                 'user_electric_fastback','user_yellow_city_cab','user_mid_engine_supercar',
                 'user_luxury_suv','user_boxy_off_roader','user_police_car','user_police_suv',
                 'user_chopper','user_scooter','user_moped','user_enduro_motorcycle',
                 'user_luxury_limousine','user_grand_tourer','user_drag_coupe',
                 'user_track_day_coupe','user_rear_engine_sports_coupe','user_hypercar',
                 'user_spectral_gt_rs','user_muscle_coupe','user_pursuit_coupe','user_police_motorcycle','user_pocket_rocket_hatch','user_compact_crossover']
        hashes=[]
        for asset_id in aliases:
            self.assertIn(asset_id,records)
            record=records[asset_id]
            asset=ROOT/record['path'].replace('res://','')
            license_file=ROOT/record['source_license'].replace('res://','')
            self.assertTrue(asset.is_file(),asset_id)
            self.assertTrue(license_file.is_file(),f'missing attribution: {asset_id}')
            self.assertGreater(asset.stat().st_size,100_000,f'expected hydrated high-detail GLB: {asset_id}')
            hashes.append(hashlib.sha256(asset.read_bytes()).hexdigest())
        self.assertEqual(len(hashes),len(set(hashes)),'premium vehicle models must be distinct')

    def test_files_have_distinct_hashes(self):
        hashes=[]
        for r in self.records:
            p=ROOT/r['path'].replace('res://','')
            hashes.append(hashlib.sha256(p.read_bytes()).hexdigest())
        self.assertEqual(len(hashes),len(set(hashes)))

if __name__=='__main__': unittest.main(verbosity=2)
