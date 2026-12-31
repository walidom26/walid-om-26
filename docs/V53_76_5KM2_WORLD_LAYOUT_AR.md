# WISE CITY RP — V53 Master World Layout (76.5 km²)

**Status:** approved spatial specification for the next world implementation pass. This document is a design/engineering target; it does not claim that the 3D geography, buildings, islands, or gameplay zones have already been implemented or device-tested.

**Supersedes:** the five-HQ and single-mainland assumptions in V52. Preserve V52's original-art, continuous-road, Arabic RTL, asset-license, and mobile-performance rules wherever they do not conflict with this V53 layout.

## 1. Exact world boundary

- World boundary: **9,000 m east-west × 8,500 m north-south = 76,500,000 m² = 76.5 km²**.
- World-space bounds: X = -4,500..+4,500 m; Z = -4,250..+4,250 m.
- Keep a single player-facing open world. Streaming may be used internally, but no visible sector borders, map tiles, disconnected loading zones, or empty artificial gaps.
- Report separately after implementation: (a) boundary area = 76.5 km², (b) actual traversable land area, (c) road/bridge surface area, (d) water area, and (e) coastline length. Never describe the rectangular boundary as 76.5 km² of walkable land.
- The current runtime constant already declares 9,000 × 8,500 m, but the inspected world geometry and landmark coordinates remain concentrated roughly within X/Z ±550 m. The dimension constant alone does **not** mean the 76.5 km² world has been built. Rebuild geography and roads at the target scale and add measured bounds/coverage tests.

## 2. Landmasses and connections

Use four principal player-facing landmasses, joined by drivable bridge/causeway routes:

1. **Main City Island / mainland:** the large central landmass. It contains the connected metropolitan road grid, downtown, residential districts, civic services, commercial districts, nightlife, and most gang neighborhoods.
2. **International Port Island:** a separate island on the south-west/western waterfront. Place container terminals, customs, warehouses, cranes, truck staging and the port takeover square here. Connect it to the main city with a long, wide, multi-lane road bridge and visible approaches on both shores.
3. **International Airport Island:** a separate island on the north-east/eastern waterfront, not attached to the city. Include runway, terminal, apron, taxiways, hangars, parking, access control and a long bridge/causeway road to the city.
4. **Amusement Island:** a separate leisure island on the south-east/eastern coast. It must have its own bridge and entrance plaza; it is not a neighborhood or a decorative park inside the city. Include a full amusement park footprint with rides, ferris wheel, roller coaster, family area, food promenade, service access and parking.

The main island also contains a northern mountain range and highlands. The military campus is outside the urban neighborhoods, deep in the mountain area, reached by a climbing mountain road/tunnel. Its site must be large enough for barracks, command buildings, vehicle yards, parade square, obstacle course, firing/training ranges, helicopter pad where suitable, perimeter security and multiple separate training fields.

The port, airport and amusement park bridges must be navigable end-to-end, have road collision, lane markings, barriers, lighting, signs, sensible grades and junctions. No bridge should end at water or connect to a non-driveable decorative island.

## 3. Six shared gang-headquarters buildings — 36 gangs

Build **exactly six** distinct headquarters buildings, distributed across separate neighborhoods and city edges. Each building contains six separately routed private gang rooms/slots, for **36 gangs total**. Each building needs its own plot, exterior silhouette, public entrance, private-room routing and parking. A gang may access only its own room and services through server-authoritative membership checks. Each gang is limited to **25 members**. Do not create ten buildings or exceed 36 gangs.

Stable design IDs:
- gang_hq_01 — west industrial warehouse
- gang_hq_02 — industrial factory quarter
- gang_hq_03 — old-town commercial block
- gang_hq_04 — southern market district
- gang_hq_05 — eastern premium commercial district
- gang_hq_06 — north-west residential district

These are six physical headquarters buildings, not six gangs and not six capture zones. Each building serves six gangs (36 total); every gang has a separate private room and server-authoritative access. Membership is capped at 25 players per gang. Entry, storage, vehicles, ranks and permissions must use the existing backend authority.

## 4. Three rectangular capture zones + cargo takeover activity

There are exactly **three main gang territory-capture squares**, clearly bounded in-world with visible perimeter treatment, four readable corners, controlled entrances and consistent scale:

1. **City Capture Square** — inside the urban city, in a dense but navigable district with surrounding cover and roads.
2. **Mountain Capture Square** — in the mountain/highland region, away from the military base's protected compound.
3. **Port Capture Square** — on the separate port island, inside the container/logistics yard.

Treat each as a genuine square gameplay footprint (not an arbitrary wide rectangle). Suggested initial blockout: 220–260 m per side, then tune using traversal/camera tests before finalizing. Keep capture boundaries distinct from ordinary safe/danger regions.

**Cargo takeover at the bar** is a separate timed/interactive goods event at the bar venue. It is not a fourth permanent territory square and must not replace the three city/mountain/port capture areas. Provide an identifiable delivery/staging room, goods spawn/interaction point, access window, contest rules, server-authoritative ownership/rewards and persistence/audit.

Territory ownership, capture progress, cooldowns, participants, rewards and war outcomes must be server-authoritative, persisted and protected against duplicate claims/reconnect abuse.

## 5. Car market and distributed dealerships

Create two different vehicle-shopping experiences:

### A. Organized public car-market square
- A large dedicated paved market/exhibition lot in the city, separate from ordinary street parking.
- Clearly painted, evenly spaced parking bays in parallel/angled rows, one vehicle per bay, directional aisles, turning radius, entrance/exit lanes, pedestrian paths, lighting, signs and a central inspection/walkway area.
- Vehicles must be aligned to bay markings and face consistently; never scatter parked cars randomly.
- Support a market interaction point for listing/inspection/trade, with ownership and payment handled by existing authoritative market/trade services.

### B. Multiple permanent dealerships in different districts
Distribute distinct dealerships by specialization and district, not one mega-showroom:
- economy/used vehicles — old-town/market district;
- standard/family vehicles — central commercial district;
- luxury vehicles — upscale quarter;
- sports/performance vehicles — race/sports district;
- legendary/exotic vehicles — premium waterfront district;
- motorcycles — a separate urban mobility district;
- commercial/heavy vehicles — industrial/logistics district.

Each dealership needs its own building, frontage, display/parking, customer entry, preview space where supported by the existing design, and its own category filter. Reuse the existing showroom, vehicle ownership, garage and trade backend paths; do not create duplicate purchase ledgers or client-trusted money handling.

## 6. City district organization

- Downtown core: skyscrapers, civic plaza, bank, government, shopping, hotels and public transport.
- Upscale quarter: villas, premium apartments, luxury retail and luxury dealership.
- General residential neighborhoods: varied blocks, local stores, schools, clinics, parks and apartments.
- Old-town/market quarter: street retail, used-car market, workshops and community facilities.
- Commercial/cultural quarter: theatre, bar, restaurants, event hall and public square.
- Industrial/logistics edge: factories, freight yards, mechanic workshops and heavy-vehicle dealership.
- Coast/beach promenade: marina, beaches, hotels, restaurants and pedestrian paths.
- Northern mountains: natural trails, scenic roads, military campus and the mountain capture square.
- Port island, airport island and amusement island remain separate as specified above.

Place mechanic job facilities in a realistic workshop/service district with bays, lifts, parts storage, customer reception and tow access. Place the taxi job depot in a transport-friendly district with marked taxi bays, dispatch/reception and quick access to main roads. Preserve the existing mechanic/taxi job logic and connect the physical sites to it.

## 7. Repository assets audited for reuse

The current main tree includes useful starting assets; reuse only after checking each model's scale, materials, license and mobile cost:
- Roads/bridges: assets/models/roads/road-straight.glb, road-bend.glb, road-crossroads.glb, elevated-highway-section.glb, highway-straight-section.glb, highway-on-ramp.glb, highway-off-ramp.glb, highway-bridge-pier.glb, highway-tunnel-portal.glb, w-beam-guardrail.glb, overhead-sign-gantry.glb, twin-arm-highway-light.glb.
- Airport: assets/models/external/cc0_buildings/airport_terminal_building.glb and airport_control_tower.glb.
- City buildings: glass_skyscraper_tower.glb, modern_office_skyscraper.glb, art_deco_skyscraper.glb, hotel_building.glb, movie_theater_building.glb, shopping_mall_building.glb, police_station.glb, hospital_building.glb, industrial_factory_building.glb, industrial_metal_warehouse.glb, domed_government_capitol.glb.
- Vehicles/market: current vehicle catalog under assets/models/catalog/vehicles/; parking and traffic props under assets/models/props/city_furniture/traffic/.
- Existing authored/user asset packs under assets/models/user_pack/ include some dealership, workshop, restaurant and resort references already called by world_expansion.gd; validate the actual model and collision before reuse.
- A dedicated production-quality amusement-park ride set still requires a separate asset review. The six gang-HQ exteriors and their six-room routing are present in the current world builder; inspect the room interiors visually before calling them final.
- Preserve assets/asset_manifest.json, assets/catalog_asset_manifest.json, attribution files and license notices when reusing or adding assets.

## 8. Existing code and integration constraints found in main

- scripts/world_expansion.gd declares WORLD_SIZE = Vector2(9000, 8500) and MAINLAND_SIZE = Vector2(6800, 7000). The runtime test checks the world boundary, island separation, road count and bridge lengths. This is stronger than a size constant alone, but a full visual sweep and Android traversal/performance test are still required before final release.
- The runtime registers three gang capture areas with legacy internal IDs `harbor_yard`, `desert_relay`, and `north_market`; their current tested positions correspond to port, mountain and city. Rename these IDs only through a coordinated backend/client migration; do not create duplicate zones.
- The current runtime builder `_create_six_gang_headquarters()` places six physical buildings and six private room anchors per building. Keep this exact 6 × 6 structure. The public car-market grid and dealership venues must continue to be checked by runtime tests.
- scripts/systems/interaction_zone_catalog.gd already defines faction/commerce interaction templates. scripts/systems/vehicle_dealership_dashboard.gd, vehicle ownership/registry systems, and the mechanic/taxi systems should be extended rather than duplicated.
- data/world_catalog.json contains existing police, hospital, mechanic, taxi, port, airport, mountain, market, theatre and faction location entries. Reconcile stale coordinates with the new world layout rather than blindly appending duplicates.
- scripts/army_headquarters.gd, scripts/republican_guard_facilities.gd, scripts/police_headquarters.gd, scripts/systems/mechanic_taxi.gd, and scripts/systems/vehicle_dealership_dashboard.gd are existing integration points. Preserve their gameplay behavior and move/attach their physical locations to the new geography.

## 9. Implementation and acceptance sequence

1. **Coordinate and geography pass:** replace the small coordinate cluster with a measured 9,000 × 8,500 m geography, coastlines, terrain, separate islands and bridge graph. Build an explicit coordinate transform/catalog; do not simply scale the root node and inadvertently enlarge collisions, player speed, interaction radii, interiors and UI.
2. **Road graph pass:** connect every district and each island; run graph-connectivity, road-surface, bridge-endpoint, grade, collision and sidewalk-overlap tests.
3. **Landmark pass:** place city services, military campus, mechanic/taxi, bar, theatre, market square and specialized dealerships on measured parcels.
4. **Faction pass:** preserve exactly six gang-HQ buildings × six gangs each (36 total), six private room routes per building, a 25-member limit per gang, and exactly three main capture squares; keep the bar cargo event separate.
5. **Asset pass:** use the audited repository assets where appropriate; source/create missing amusement rides and unique gang interiors with recorded licenses and attribution.
6. **Gameplay integration:** connect all doors, interiors, markets, dealerships, jobs, faction permissions, capture events and cargo event to existing systems and server authority.
7. **Automated gates:** assert world boundary dimensions; distinct island polygons; bridge-to-road continuity; exactly six HQ IDs, six room routes per building, 36 total gang slots and a 25-member limit per gang; exactly three capture squares with square footprints; cargo event at bar; market bay count/alignment; unique dealership categories and district separation; no duplicate/stale catalog entries.
8. **Visual/mobile gates:** produce day/night overview captures, inspect each district, then measure Godot frame time, memory, load hitches and thermal performance on Android low/medium devices. Do not claim APK/device readiness from desktop tests.

## 10. Non-negotiable quality rules

- Arabic-first RTL, functional labels and interactions.
- One coherent, connected world; internal streaming must be invisible.
- No copied OneState map/assets/logo; use general gameplay patterns only.
- No low-poly placeholder blocks, repeated building rows that look cloned, duplicate gang interiors, fake doors or decorative-only interaction buttons.
- Keep roads, sidewalks, buildings, parking, collision and entrances spatially correct.
- Preserve the existing project and systems; no destructive reset or removal of assets merely to make the map look larger.
- A map label, asset in a folder, catalog record or design document is not proof of an implemented feature.