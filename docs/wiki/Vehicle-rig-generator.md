# Vehicle rig generator

## Choose a layout

In Object Mode open **Blender Tools VI → Vehicle Rig & Collision → New Vehicle Rig** in the 3D View sidebar. **Basic** works offline from dimensions. The 0.13.1 development build also provides 29 reference layouts. Nothing is written to the game.

1. Choose **Vehicle type** and **Layout**. Each row gives the source ID and the measured counts. Axles and steering side come from that layout. For example, choose **Truck → biff** for three axles or **Truck → benson** for two.
2. Select the game folder, or a folder with all three unpacked RSC8 fragments for that exact ID. For **Pickup → bison1800**, supply `bison1800_hi.zft`, `bison1800_mid.zft` and `bison1800.zft`. A previously selected game folder is reused when available. The rig reads the reference at creation time. No game files are bundled.
3. **Passengers** excludes the driver. Zero keeps the driver's marker on a seated layout. Basic supports up to three passengers. A reference starts with its native seats, front first and driver side first within a row. It preserves numbered rows and motorcycle seat names. **Exhaust** selects outlets by their X position. Stock layouts offer the sides present on the model. **Original** keeps every native outlet, including centre outlets. Open **Panel and dimension options** to change the doors, bonnet, boot or dimensions.
4. Zero preserves the stock wheelbase and track. Enter metres to scale longitudinal or lateral pivot and box positions about the resource origin. Wheelbase spans the first and last axles. Track uses the outer mounts of the foremost axle. Tyre dimensions stay unchanged.
5. The new armature and wire collection become the active export rig. Existing objects stay in the scene. Move pivots in Edit Mode and adjust the separate collision shapes. Use Pose Mode to check opening direction and travel. The export uses the rest pose. Each enabled **VI Joint Limits** constraint writes local XYZ limits in radians. Mute or remove it to omit that record.
6. Assign each moving mesh to its **Rigid bone** at every LOD. Confirm **Export authored rig and collision**, then check and export with a compatible rendering template. The layout source and export template are separate choices. The generator does not bind existing meshes, add skin weights, register vehicles or change archives.

The generated subset includes the root, `chassis_dummy`, shell, selected controls, panel and seat markers, wheel mounts and their parent chains. The writer rebuilds array indices and child links. It retains native name IDs and tags. Wheel collision discs use the stock sizes. Chassis and panel boxes approximate selected hulls and can overlap, especially around wheel wells. Review their fit and mass. Suspension solvers, sliding joints, breakage and damage behaviour require further work.

## Position the main bones

The sidebar lists the visible bone collections. Click a bone name to select the entire bone in Edit Mode. Press **G** to move it, then use **Finish Positioning**. This also lets you select bones with overlapping pivots. The **Panels**, **Helpers** and **Show collision** controls reveal additional parts without changing what is exported. If you move a wheel, also check its separate disc and drive marker.

| Group | Visible by default when present |
| --- | --- |
| Main | `chassis`, `chassis_dummy`, `bodyshell`, `chassis_lowlod`, wheel mounts, `steeringwheel` or `handlebars` |
| Equipment | `engine`, `fuel_tank`, `overheat`, `dashglow`, `wheel_lf_drive`, `wheel_lr_drive` |
| Seats | Driver or rider and selected passenger markers |
| Exhaust | Selected outlet markers, separate from their pipe and mesh parents |

For **Pickup → bison1800**, three passengers give four markers. Use `seat_dside_f` for the driver, `seat_pside_f` for the front passenger and `seat_dside_r` and `seat_pside_r` for the rear row. The left outlet is `exhaust` and the right one is `exhaust_2`. Filtering a stock rig keeps each original ID. On `windsor2` the first two outlets are both on the left. On `fcr` both are on the right. Basic uses `exhaust` for a single outlet and adds `exhaust_2` for a pair. Marker placement alone does not configure passenger occupancy or exhaust effects in the game.

## Measured layouts

| Type | Reference IDs | Distinguishing features |
| --- | --- | --- |
| Car | `primo`, `banshee`, `infernus2`, `windsor2` | Four-door sedan, two-seat sports car, X-axis door hinges and rear-hinged doors |
| SUV | `granger`, `hellion` | Four or two doors |
| Pickup | `bison1800`, `bison900`, `ganado`, `riataclassic` | Four or two doors, two to six seat markers, separate tailgate on selected two-door layouts |
| Van | `burrito`, `journey` | Four or three door joints and six markers |
| Truck | `benson`, `biff`, `hauler` | Two or three axles, twin tyres, cab with or without a bonnet |
| Bus | `bus2`, `coach` | Four doors or one passenger door, four or ten seat markers |
| Motorbike | `carbonrs`, `fcr` | Centreline wheels and one or two seat markers |
| Bicycle | `bmx`, `cruiser` | Centreline wheels, narrow tyre discs and steering through `wheel_turn_lf` |
| Quad | `blazer4`, `verus` | Paired wheels and handlebars |
| Trailer | `trailerfuel`, `trailerfood`, `freighttrailer` | One, two or three axles without a steering wheel |
| Boat | `dinghy`, `squalo`, `blade500` | Left or right helm, no wheel mounts, rear hinges on `blade500` |

## What matches across vehicles?

The 1.0.2.1 inventory covers 327 catalogue vehicles in 45 primary archives, 981 ZFT files and 1,308 render levels. It excludes detachable extras, configurations and separate batch silhouettes. For every model the three fragments agreed on bone names, hashes, tags, parents, rest pivots (six decimal places), local axes (seven places), joint limits and group-to-collider links. The six differing flag records in the Base fragment of `trailers` rule it out as a preset. Across LODs, 325 vehicles changed the set of bones referenced by weighted vertices.

Only `chassis_dummy` appears with that exact spelling in all 327 rigs. Group zero belongs to `chassis` on 325 and `Chassis` on two. The generator uses the lowercase root. Across the 24 pickups, 112 bone names are common, ten models have both rear door joints and five have a boot joint. None of those five also has both rear door joints. A four-door Raptor with an independent tailgate still needs a manually fitted tailgate.

| Archive category | Vehicles | Common names | Optional names | Wheel name sets | Door name sets |
| --- | ---: | ---: | ---: | ---: | ---: |
| cars_sedan | 25 | 176 | 542 | 1 | 1 |
| cars_suv | 18 | 161 | 551 | 1 | 2 |
| cars_pickup | 24 | 112 | 612 | 2 | 2 |
| vans | 15 | 26 | 710 | 3 | 5 |
| trucks | 11 | 153 | 465 | 2 | 2 |
| bus | 7 | 96 | 679 | 3 | 3 |
| motorbikes | 17 | 22 | 345 | 1 | 1 |
| bicycles-scooters-mobility | 12 | 4 | 194 | 3 | 1 |
| quads | 3 | 87 | 190 | 1 | 1 |
| trailers | 26 | 4 | 230 | 7 | 4 |
| boats_small | 5 | 14 | 99 | 1 | 1 |
| boats_speed | 6 | 23 | 129 | 1 | 2 |
| flyers | 18 | 6 | 887 | 8 | 6 |
| trains | 9 | 9 | 364 | 3 | 5 |

Common names are the intersection within that archive category. Optional names occur on at least one but fewer than all members. A wheel or door set counts distinct exact mount or hinge name combinations. Use manual rigging for aircraft, tracked vehicles, rail vehicles and sliding doors. Some use the same wheel names for very different mechanisms. In particular, 39 vehicles have numbered middle pairs and some have separate inner tyres. Helpers ending in `_drive` do not represent extra tyre mounts.

## Reproduce the checks

Use a Python environment with NumPy for the inventory and Blender 4.5 for the pose and export tests. Use a new local report directory. Keep the generated records and game data private.

```powershell
python tools/vehicle_rig_audit.py "$game" .local/rig-inventory
& $blender -b --factory-startup --disable-autoexec --python-exit-code 1 --python tests/rig_smoke.py -- "$game" "$templateFolder" "$templateId"
```

The audit writes per-model comparisons in `inventory.csv`, all archive categories in `families.json`, totals in `summary.json` and per-fragment data in `data.jsonl.gz`. The Blender test compares generated rest transforms against original quaternion records, poses hinges and steering controls, checks wheel centres and reads back three exports per layout using a small rigid test mesh. Blender's roll reconstruction near local negative Y can slightly change axes, so the checks separate pivot error (0.02 mm) from unit-axis error (0.0002). An optional final argument writes the decoded High virtual block for the Explorer Biff reader test to a new file.

These checks cover file structure and Blender poses. In-game physics, animation, spawning and archive persistence remain unverified.
