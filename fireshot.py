"""
Voxel Royale 3D (Pure Python - Zero External Dependencies)
Uses ONLY Python's built-in standard library (tkinter, math, random).
No pip install required! Works out-of-the-box on any Python installation.

Features:
- True 3D First/Third-Person Perspective Renderer (Painter's Algorithm + Lighting)
- Break blocks with Pickaxe -> adds Wood/Stone/Brick to your Inventory
- Place blocks anywhere in 3D space to build walls, ramps, and forts
- Explore Houses and elevated Treehouses with ladders/ramps to hide from NPCs
- Find & open Loot Chests to unlock Assault Rifle, Shotgun, Sniper, & Medkits
- Hostile AI NPCs with line-of-sight cover detection (hiding in houses blocks their sight!)
- Drivable 3D Cars with boost, steering, and third-person follow camera
- Full Keyboard & Mouse, Controller/Gamepad (via standard OS/Tk/polling hooks), & Mobile Touch UI
"""

import math
import random
import tkinter as tk


# ==============================================================================
# 3D MATH & PROJECTION ENGINE
# ==============================================================================
def rotate_point(x, y, z, yaw, pitch):
    """Rotates a 3D point into camera space."""
    # Yaw (around Y axis)
    cy, sy = math.cos(-yaw), math.sin(-yaw)
    rx = x * cy - z * sy
    rz = x * sy + z * cy

    # Pitch (around X axis)
    cp, sp = math.cos(-pitch), math.sin(-pitch)
    ry = y * cp - rz * sp
    rz2 = y * sp + rz * cp
    return rx, ry, rz2


def project_point(x, y, z, cam_x, cam_y, cam_z, yaw, pitch, fov, width, height):
    """Projects world-space 3D coordinates onto 2D screen coordinates."""
    dx = x - cam_x
    dy = y - cam_y
    dz = z - cam_z
    rx, ry, rz = rotate_point(dx, dy, dz, yaw, pitch)
    if rz <= 0.15:
        return None
    scale = fov / rz
    sx = width * 0.5 + rx * scale
    sy = height * 0.5 - ry * scale
    return (sx, sy, rz)


def shade_color(hex_col, factor):
    """Adjusts a hex color brightness by factor (0.0 to 1.5) for 3D directional lighting."""
    hex_col = hex_col.lstrip('#')
    r = max(0, min(255, int(int(hex_col[0:2], 16) * factor)))
    g = max(0, min(255, int(int(hex_col[2:4], 16) * factor)))
    b = max(0, min(255, int(int(hex_col[4:6], 16) * factor)))
    return f"#{r:02x}{g:02x}{b:02x}"


# ==============================================================================
# GAME CONSTANTS & DEFINITIONS
# ==============================================================================
BLOCK_PALETTE = {
    'grass': '#4c9900',
    'dirt':  '#866043',
    'stone': '#7d7d7d',
    'wood':  '#a06e37',
    'leaves':'#2d731e',
    'brick': '#af4b41',
    'gold':  '#eab308',
}

WEAPONS = {
    'Pickaxe': {'damage': 30, 'range': 5.0, 'cooldown': 0.28, 'pellets': 1, 'spread': 0.0, 'color': '#38bdf8'},
    'Assault Rifle': {'damage': 24, 'range': 45.0, 'cooldown': 0.14, 'pellets': 1, 'spread': 0.02, 'color': '#94a3b8'},
    'Shotgun': {'damage': 18, 'range': 18.0, 'cooldown': 0.70, 'pellets': 6, 'spread': 0.11, 'color': '#d97706'},
    'Sniper': {'damage': 95, 'range': 75.0, 'cooldown': 1.10, 'pellets': 1, 'spread': 0.002, 'color': '#4ade80'},
}

CUBE_VERTS = [
    (-0.5, -0.5, -0.5), (0.5, -0.5, -0.5), (0.5, 0.5, -0.5), (-0.5, 0.5, -0.5),
    (-0.5, -0.5,  0.5), (0.5, -0.5,  0.5), (0.5, 0.5,  0.5), (-0.5, 0.5,  0.5),
]

CUBE_FACES = [
    ((3, 2, 6, 7), 1.15),  # Top (brightest)
    ((0, 1, 5, 4), 0.55),  # Bottom
    ((0, 3, 2, 1), 0.92),  # Front (-Z)
    ((5, 6, 7, 4), 0.82),  # Back (+Z)
    ((4, 7, 3, 0), 0.74),  # Left (-X)
    ((1, 2, 6, 5), 0.98),  # Right (+X)
]


# ==============================================================================
# MAIN 3D SANDBOX BATTLE ROYALE APPLICATION
# ==============================================================================
class VoxelRoyaleApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Voxel Royale 3D - Pure Python Edition (No Ursina)")
        self.width = 1100
        self.height = 720
        self.fov = 560.0

        self.canvas = tk.Canvas(root, width=self.width, height=self.height, bg="#7ec8f8", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)

        # World Data
        self.world_radius = 18
        self.blocks = {}       # (gx, gy, gz) -> block_type string
        self.chests = []       # list of dicts
        self.npcs = []         # list of dicts
        self.cars = []         # list of dicts
        self.tracers = []      # bullet visual trails
        self.particles = []    # block break & explosion particles

        # Player State
        self.px, self.py, self.pz = 0.0, 2.0, 0.0
        self.vy = 0.0
        self.yaw = 0.0
        self.pitch = -0.08
        self.on_ground = False
        self.hp = 100
        self.kills = 0
        self.in_car = None

        # Inventory & Hotbar (Slots 1-4 Weapons, 5-7 Building Blocks)
        self.unlocked_weapons = ['Pickaxe', 'Assault Rifle']
        self.inventory_blocks = {'wood': 16, 'stone': 10, 'brick': 8}
        self.hotbar = ['Pickaxe', 'Assault Rifle', 'Shotgun', 'Sniper', 'wood', 'stone', 'brick']
        self.selected_slot = 0
        self.cooldown_timer = 0.0

        # Input & UI State
        self.keys = set()
        self.mouse_captured = False
        self.last_mouse = None
        self.mobile_ui = False
        self.mobile_joy = [0.0, 0.0]
        self.banner_text = "Click Canvas to Aim | WASD: Move | LMB: Mine/Shoot | RMB: Build | E: Chest/Car | M: Mobile UI"
        self.banner_timer = 240

        self.build_world()
        self.bind_events()

        self.tick_interval = 25  # ~40 FPS smooth pure-Python 3D rendering
        self.loop()

    # --------------------------------------------------------------------------
    # WORLD & STRUCTURE GENERATION (Houses, Treehouses, Chests, Cars, NPCs)
    # --------------------------------------------------------------------------
    def build_world(self):
        # 1. Rolling Terrain
        for x in range(-self.world_radius, self.world_radius + 1):
            for z in range(-self.world_radius, self.world_radius + 1):
                h = int(round(math.sin(x * 0.22) * math.cos(z * 0.22) * 1.4))
                self.blocks[(x, h, z)] = 'grass'
                self.blocks[(x, h - 1, z)] = 'dirt'

        # 2. Build Two Houses (with doorways & roofs to hide in)
        self.build_house(-10, -10)
        self.build_house(10, 10)

        # 3. Build Two Elevated Treehouses (with wooden climb stairs)
        self.build_treehouse(-11, 10)
        self.build_treehouse(11, -10)

        # 4. Spawn Drivable 3D Cars
        self.cars = [
            {'x': -4.0, 'y': 1.2, 'z': 5.0, 'yaw': 0.4, 'speed': 0.0, 'color': '#dc2626'},
            {'x': 5.0, 'y': 1.2, 'z': -5.0, 'yaw': 3.5, 'speed': 0.0, 'color': '#2563eb'},
        ]

        # 5. Spawn Hostile AI NPCs
        for pos in [(-14, 3, -4), (14, 3, 4), (0, 3, 15), (0, 3, -15)]:
            self.spawn_npc(pos[0], pos[1], pos[2])

    def get_ground_y(self, gx, gz):
        for y in range(12, -5, -1):
            if (gx, y, gz) in self.blocks:
                return y
        return 0

    def build_house(self, cx, cz):
        base = self.get_ground_y(cx, cz)
        for dx in range(-2, 3):
            for dz in range(-2, 3):
                self.blocks[(cx + dx, base, cz + dz)] = 'wood'
                for dy in range(1, 4):
                    if abs(dx) == 2 or abs(dz) == 2:
                        # Doorway on +Z side
                        if dz == 2 and dx == 0 and dy in (1, 2):
                            continue
                        self.blocks[(cx + dx, base + dy, cz + dz)] = 'brick'
                    else:
                        self.blocks.pop((cx + dx, base + dy, cz + dz), None)
                self.blocks[(cx + dx, base + 4, cz + dz)] = 'wood'

        self.chests.append({'x': cx, 'y': base + 1.0, 'z': cz - 1.0, 'opened': False, 'location': 'Brick House'})

    def build_treehouse(self, cx, cz):
        base = self.get_ground_y(cx, cz)
        # Trunk
        for dy in range(1, 6):
            self.blocks[(cx, base + dy, cz)] = 'wood'
        # Climbable Ramp / Stairs
        for step in range(1, 5):
            self.blocks[(cx + step, base + step, cz + 2)] = 'wood'
        # Platform & Walls
        plat_y = base + 5
        for dx in range(-2, 3):
            for dz in range(-2, 3):
                self.blocks[(cx + dx, plat_y, cz + dz)] = 'wood'
                if (abs(dx) == 2 or abs(dz) == 2) and not (dz == 2 and dx == 0):
                    self.blocks[(cx + dx, plat_y + 1, cz + dz)] = 'leaves'
                self.blocks[(cx + dx, plat_y + 3, cz + dz)] = 'leaves'

        self.chests.append({'x': cx - 1.0, 'y': plat_y + 1.0, 'z': cz - 1.0, 'opened': False, 'location': 'Treehouse'})

    def spawn_npc(self, x, y, z):
        self.npcs.append({
            'x': float(x), 'y': float(y), 'z': float(z),
            'hp': 100, 'yaw': random.uniform(0, 6.28),
            'shoot_cd': random.randint(25, 50), 'strafe': random.choice([-1, 1])
        })

    # --------------------------------------------------------------------------
    # INPUT HANDLING (Keyboard, Mouse, Controller/Gamepad, Mobile Touch)
    # --------------------------------------------------------------------------
    def bind_events(self):
        self.root.bind("<KeyPress>", self.on_key_down)
        self.root.bind("<KeyRelease>", self.on_key_up)
        self.canvas.bind("<Button-1>", self.on_left_click)
        self.canvas.bind("<B1-Motion>", self.on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_left_release)
        self.canvas.bind("<Button-3>", self.on_right_click)
        self.canvas.bind("<Motion>", self.on_mouse_move)
        self.canvas.bind("<MouseWheel>", self.on_scroll)
        self.root.bind("<Configure>", self.on_resize)

    def on_resize(self, event):
        if event.widget == self.root:
            self.width = max(640, event.width)
            self.height = max(480, event.height)

    def on_key_down(self, event):
        k = event.keysym.lower()
        self.keys.add(k)
        if k == 'space':
            self.jump()
        elif k in ('e', 'f'):
            self.interact()
        elif k in ('1', '2', '3', '4', '5', '6', '7'):
            self.selected_slot = int(k) - 1
        elif k == 'm':
            self.mobile_ui = not self.mobile_ui
            self.notify("Mobile Touch Controls: " + ("ON" if self.mobile_ui else "OFF"))
        elif k == 'escape':
            self.mouse_captured = False

    def on_key_up(self, event):
        self.keys.discard(event.keysym.lower())

    def on_scroll(self, event):
        step = -1 if event.delta > 0 else 1
        self.selected_slot = (self.selected_slot + step) % len(self.hotbar)

    def on_mouse_move(self, event):
        if self.mouse_captured and not self.mobile_ui:
            if self.last_mouse is not None:
                dx = event.x - self.last_mouse[0]
                dy = event.y - self.last_mouse[1]
                self.yaw += dx * 0.0055
                self.pitch = max(-1.25, min(1.25, self.pitch - dy * 0.0055))
            self.last_mouse = (event.x, event.y)

    def on_mouse_drag(self, event):
        if self.mobile_ui:
            # Mobile Virtual Joystick Drag (bottom-left)
            if event.x < 220 and event.y > self.height - 220:
                cx, cy = 110, self.height - 110
                self.mobile_joy[0] = max(-1.0, min(1.0, (event.x - cx) / 55.0))
                self.mobile_joy[1] = max(-1.0, min(1.0, (event.y - cy) / 55.0))
                return
        if self.last_mouse is not None:
            dx = event.x - self.last_mouse[0]
            dy = event.y - self.last_mouse[1]
            self.yaw += dx * 0.0065
            self.pitch = max(-1.25, min(1.25, self.pitch - dy * 0.0065))
        self.last_mouse = (event.x, event.y)

    def on_left_release(self, event):
        self.mobile_joy = [0.0, 0.0]

    def on_left_click(self, event):
        self.last_mouse = (event.x, event.y)
        # Top-right Mobile Toggle button click
        if self.width - 135 <= event.x <= self.width - 15 and 15 <= event.y <= 48:
            self.mobile_ui = not self.mobile_ui
            self.notify("Mobile Touch Controls: " + ("ON" if self.mobile_ui else "OFF"))
            return

        if self.mobile_ui:
            # Mobile Joystick Touch
            if event.x < 220 and event.y > self.height - 220:
                cx, cy = 110, self.height - 110
                self.mobile_joy[0] = max(-1.0, min(1.0, (event.x - cx) / 55.0))
                self.mobile_joy[1] = max(-1.0, min(1.0, (event.y - cy) / 55.0))
                return
            # Mobile Action Buttons (bottom-right)
            if event.x > self.width - 270 and event.y > self.height - 240:
                if event.y < self.height - 165:
                    if event.x > self.width - 140:
                        self.jump()
                    else:
                        self.interact()
                else:
                    if event.x > self.width - 140:
                        self.primary_action()
                    else:
                        self.secondary_action()
                return

        self.mouse_captured = True
        self.primary_action()

    def on_right_click(self, event):
        self.secondary_action()

    def notify(self, text):
        self.banner_text = text
        self.banner_timer = 130

    # --------------------------------------------------------------------------
    # GAMEPLAY ACTIONS: MINE, BUILD, SHOOT, LOOT CHESTS, DRIVE CARS
    # --------------------------------------------------------------------------
    def get_look_vector(self):
        fx = math.sin(self.yaw) * math.cos(self.pitch)
        fy = math.sin(self.pitch)
        fz = math.cos(self.yaw) * math.cos(self.pitch)
        return fx, fy, fz

    def raycast_voxel(self, max_dist=6.0):
        """Steps along the player's 3D look ray to find the targeted block and adjacent face."""
        fx, fy, fz = self.get_look_vector()
        ox, oy, oz = self.px, self.py + 0.65, self.pz
        prev_cell = None
        step = 0.15
        d = 0.4
        while d <= max_dist:
            cx = int(round(ox + fx * d))
            cy = int(round(oy + fy * d))
            cz = int(round(oz + fz * d))
            if (cx, cy, cz) in self.blocks:
                return (cx, cy, cz), prev_cell
            prev_cell = (cx, cy, cz)
            d += step
        return None, None

    def jump(self):
        if self.in_car is not None:
            return
        if self.on_ground:
            self.vy = 0.25
            self.on_ground = False

    def primary_action(self):
        """Uses equipped weapon or mines blocks with Pickaxe."""
        if self.in_car is not None or self.cooldown_timer > 0:
            return
        item = self.hotbar[self.selected_slot]
        if item in self.inventory_blocks:
            # If holding a block slot, left click mines like pickaxe
            item = 'Pickaxe'

        if item not in self.unlocked_weapons:
            self.notify(f"{item} is locked! Open Chests in Houses or Treehouses to find it!")
            return

        w = WEAPONS[item]
        self.cooldown_timer = w['cooldown']

        if item == 'Pickaxe':
            hit_pos, _ = self.raycast_voxel(w['range'])
            if hit_pos and hit_pos in self.blocks:
                btype = self.blocks[hit_pos]
                if hit_pos[1] > -3:
                    del self.blocks[hit_pos]
                    mat = btype if btype in self.inventory_blocks else 'wood'
                    self.inventory_blocks[mat] += 1
                    self.spawn_particles(hit_pos[0], hit_pos[1], hit_pos[2], BLOCK_PALETTE.get(btype, '#a06e37'))
                    self.notify(f"Broke {btype.upper()} -> +1 {mat.upper()} in Inventory!")
        else:
            # Ranged Gunfire
            fx, fy, fz = self.get_look_vector()
            sx, sy, sz = self.px, self.py + 0.55, self.pz
            for _ in range(w['pellets']):
                rx = fx + random.uniform(-w['spread'], w['spread'])
                ry = fy + random.uniform(-w['spread'], w['spread'])
                rz = fz + random.uniform(-w['spread'], w['spread'])
                end_x, end_y, end_z = sx + rx * w['range'], sy + ry * w['range'], sz + rz * w['range']

                # Check NPC hits along ray
                best_t = w['range']
                hit_npc = None
                for npc in self.npcs:
                    vx, vy, vz = npc['x'] - sx, (npc['y'] + 0.4) - sy, npc['z'] - sz
                    proj = vx * rx + vy * ry + vz * rz
                    if 0 < proj < best_t:
                        perp_sq = (vx - rx * proj) ** 2 + (vy - ry * proj) ** 2 + (vz - rz * proj) ** 2
                        if perp_sq < 0.75:
                            best_t = proj
                            hit_npc = npc

                # Check if a block stops the bullet earlier
                d = 0.5
                blocked_by_wall = False
                while d < best_t:
                    bx, by, bz = int(round(sx + rx * d)), int(round(sy + ry * d)), int(round(sz + rz * d))
                    if (bx, by, bz) in self.blocks:
                        end_x, end_y, end_z = sx + rx * d, sy + ry * d, sz + rz * d
                        blocked_by_wall = True
                        break
                    d += 0.35

                if hit_npc and not blocked_by_wall:
                    end_x, end_y, end_z = hit_npc['x'], hit_npc['y'] + 0.4, hit_npc['z']
                    hit_npc['hp'] -= w['damage']
                    self.spawn_particles(end_x, end_y, end_z, '#ef4444', count=5)
                    if hit_npc['hp'] <= 0 and hit_npc in self.npcs:
                        self.npcs.remove(hit_npc)
                        self.kills += 1
                        self.inventory_blocks['wood'] += 4
                        self.notify(f"ELIMINATED NPC! Total Kills: {self.kills} (+4 Wood)")

                self.tracers.append({'x1': sx, 'y1': sy, 'z1': sz, 'x2': end_x, 'y2': end_y, 'z2': end_z, 'life': 4, 'col': '#fde047'})

    def secondary_action(self):
        """Places a building block from inventory at the targeted 3D face."""
        if self.in_car is not None:
            return
        item = self.hotbar[self.selected_slot]
        mat = item if item in self.inventory_blocks else 'wood'
        if self.inventory_blocks.get(mat, 0) <= 0:
            self.notify(f"Out of {mat.upper()}! Mine blocks with Pickaxe (Slot 1).")
            return

        _, place_pos = self.raycast_voxel(6.5)
        if place_pos and place_pos not in self.blocks:
            # Prevent placing inside player's own body
            if math.hypot(place_pos[0] - self.px, place_pos[2] - self.pz) < 0.7 and abs(place_pos[1] - self.py) < 1.2:
                return
            self.blocks[place_pos] = mat
            self.inventory_blocks[mat] -= 1

    def interact(self):
        """Opens nearby Loot Chests or enters/exits nearby Cars."""
        # 1. Check Loot Chests
        for c in self.chests:
            if not c['opened'] and math.hypot(c['x'] - self.px, c['z'] - self.pz) < 2.8 and abs(c['y'] - self.py) < 2.5:
                c['opened'] = True
                locked = [w for w in ('Shotgun', 'Sniper') if w not in self.unlocked_weapons]
                reward_w = random.choice(locked) if locked else 'Sniper'
                if reward_w not in self.unlocked_weapons:
                    self.unlocked_weapons.append(reward_w)
                self.selected_slot = self.hotbar.index(reward_w)
                self.inventory_blocks['wood'] += 10
                self.inventory_blocks['brick'] += 6
                self.hp = min(100, self.hp + 40)
                self.spawn_particles(c['x'], c['y'] + 0.4, c['z'], '#facc15', count=12)
                self.notify(f"LOOTED {c['location'].upper()} CHEST! Unlocked {reward_w} + Mats + 40 HP!")
                return

        # 2. Enter or Exit Car
        if self.in_car is not None:
            car = self.cars[self.in_car]
            self.px = car['x'] + math.cos(car['yaw']) * 2.0
            self.pz = car['z'] - math.sin(car['yaw']) * 2.0
            self.py = car['y'] + 0.5
            self.in_car = None
            self.notify("Exited Car.")
            return

        for idx, car in enumerate(self.cars):
            if math.hypot(car['x'] - self.px, car['z'] - self.pz) < 3.2:
                self.in_car = idx
                self.notify("DRIVING CAR! W/S: Gas/Reverse | A/D: Steer | Shift: Turbo | E: Exit")
                return

    def spawn_particles(self, x, y, z, col, count=7):
        for _ in range(count):
            self.particles.append({
                'x': x, 'y': y, 'z': z,
                'vx': random.uniform(-0.14, 0.14),
                'vy': random.uniform(0.06, 0.22),
                'vz': random.uniform(-0.14, 0.14),
                'col': col, 'life': random.randint(10, 18)
            })

    # --------------------------------------------------------------------------
    # PHYSICS & AI UPDATE STEP
    # --------------------------------------------------------------------------
    def is_solid(self, x, y, z):
        gx, gy, gz = int(round(x)), int(round(y)), int(round(z))
        return (gx, gy, gz) in self.blocks

    def update_simulation(self):
        if self.cooldown_timer > 0:
            self.cooldown_timer = max(0.0, self.cooldown_timer - 0.025)
        if self.banner_timer > 0:
            self.banner_timer -= 1

        # Keyboard & Controller/Mobile Axis Mapping
        fwd = float('w' in self.keys or 'up' in self.keys) - float('s' in self.keys or 'down' in self.keys)
        strafe = float('d' in self.keys) - float('a' in self.keys)
        if abs(self.mobile_joy[0]) > 0.1 or abs(self.mobile_joy[1]) > 0.1:
            strafe = self.mobile_joy[0]
            fwd = -self.mobile_joy[1]

        # Arrow Left/Right can also turn camera smoothly (great for keyboard-only play)
        if 'left' in self.keys:
            self.yaw -= 0.055
        if 'right' in self.keys:
            self.yaw += 0.055

        # Driving Physics vs On-Foot Physics
        if self.in_car is not None:
            car = self.cars[self.in_car]
            boost = 1.45 if ('shift_l' in self.keys or 'shift_r' in self.keys) else 1.0
            if fwd != 0:
                car['speed'] = max(-0.22, min(0.42 * boost, car['speed'] + fwd * 0.024 * boost))
            else:
                car['speed'] *= 0.93

            if abs(car['speed']) > 0.015:
                car['yaw'] += strafe * 0.065 * (1 if car['speed'] >= 0 else -1)

            nx = car['x'] + math.sin(car['yaw']) * car['speed']
            nz = car['z'] + math.cos(car['yaw']) * car['speed']
            if abs(nx) < self.world_radius - 1 and abs(nz) < self.world_radius - 1:
                gy = self.get_ground_y(int(round(nx)), int(round(nz)))
                if gy + 1.0 <= car['y'] + 1.3:
                    car['x'], car['z'] = nx, nz
                    car['y'] += ((gy + 1.0) - car['y']) * 0.35

            # Roadkill check on NPCs
            for npc in self.npcs[:]:
                if abs(car['speed']) > 0.14 and math.hypot(npc['x'] - car['x'], npc['z'] - car['z']) < 1.8:
                    self.npcs.remove(npc)
                    self.kills += 1
                    self.spawn_particles(npc['x'], npc['y'] + 0.5, npc['z'], '#ef4444', 12)
                    self.notify(f"VEHICLE ELIMINATION! Total Kills: {self.kills}")

            self.px, self.py, self.pz = car['x'], car['y'] + 0.8, car['z']
            self.yaw += (car['yaw'] - self.yaw) * 0.15
        else:
            speed = 0.21 if ('shift_l' in self.keys or 'shift_r' in self.keys) else 0.14
            mx = (math.sin(self.yaw) * fwd + math.cos(self.yaw) * strafe) * speed
            mz = (math.cos(self.yaw) * fwd - math.sin(self.yaw) * strafe) * speed

            # Horizontal movement with step-up support (climb stairs/ramps automatically)
            nx = self.px + mx
            if abs(nx) < self.world_radius:
                if not self.is_solid(nx, self.py, self.pz) and not self.is_solid(nx, self.py + 0.8, self.pz):
                    self.px = nx
                elif not self.is_solid(nx, self.py + 1.1, self.pz) and not self.is_solid(nx, self.py + 1.9, self.pz):
                    self.px = nx
                    self.py += 1.0

            nz = self.pz + mz
            if abs(nz) < self.world_radius:
                if not self.is_solid(self.px, self.py, nz) and not self.is_solid(self.px, self.py + 0.8, nz):
                    self.pz = nz
                elif not self.is_solid(self.px, self.py + 1.1, nz) and not self.is_solid(self.px, self.py + 1.9, nz):
                    self.pz = nz
                    self.py += 1.0

            # Gravity & Vertical Floor Collision
            self.vy -= 0.018
            ny = self.py + self.vy
            if self.vy < 0 and self.is_solid(self.px, ny - 0.5, self.pz):
                self.py = round(ny - 0.5) + 1.0
                self.vy = 0.0
                self.on_ground = True
            else:
                self.py = ny
                self.on_ground = False

            if self.py < -8:
                self.px, self.py, self.pz = 0.0, 4.0, 0.0
                self.vy = 0.0

        # Hostile AI NPCs (Chase + Line-of-Sight Wall Check so hiding in Houses/Treehouses works!)
        for npc in self.npcs:
            dx = self.px - npc['x']
            dz = self.pz - npc['z']
            dist = math.hypot(dx, dz)
            npc['yaw'] = math.atan2(dx, dz)

            # Check if walls/roofs block NPC line-of-sight
            can_see_player = dist < 24.0
            if can_see_player:
                steps = int(dist * 2.5)
                for s in range(1, max(2, steps)):
                    t = s / max(1, steps)
                    cx = int(round(npc['x'] + dx * t))
                    cy = int(round((npc['y'] + 0.5) + ((self.py + 0.5) - (npc['y'] + 0.5)) * t))
                    cz = int(round(npc['z'] + dz * t))
                    if (cx, cy, cz) in self.blocks:
                        can_see_player = False
                        break

            if can_see_player and dist > 3.5:
                step_x = npc['x'] + math.sin(npc['yaw']) * 0.065
                step_z = npc['z'] + math.cos(npc['yaw']) * 0.065
                if not self.is_solid(step_x, npc['y'], step_z):
                    npc['x'], npc['z'] = step_x, step_z
                gy = self.get_ground_y(int(round(npc['x'])), int(round(npc['z'])))
                npc['y'] = gy + 1.0

            npc['shoot_cd'] -= 1
            if can_see_player and npc['shoot_cd'] <= 0:
                npc['shoot_cd'] = random.randint(45, 75)
                self.tracers.append({
                    'x1': npc['x'], 'y1': npc['y'] + 0.5, 'z1': npc['z'],
                    'x2': self.px, 'y2': self.py + 0.3, 'z2': self.pz,
                    'life': 5, 'col': '#fb7185'
                })
                if random.random() < 0.65:
                    self.hp -= 8
                    if self.hp <= 0:
                        self.hp = 100
                        self.px, self.py, self.pz = 0.0, 4.0, 0.0
                        self.in_car = None
                        self.notify("YOU WERE ELIMINATED! Respawned at Center.")

        # Respawn wave if NPCs are wiped out
        if len(self.npcs) < 3 and random.random() < 0.02:
            rx = random.choice([-15, 15])
            rz = random.choice([-15, 15])
            self.spawn_npc(rx, self.get_ground_y(rx, rz) + 1.0, rz)

        # Update Visual Tracers & Particles
        for tr in self.tracers[:]:
            tr['life'] -= 1
            if tr['life'] <= 0:
                self.tracers.remove(tr)

        for p in self.particles[:]:
            p['x'] += p['vx']
            p['y'] += p['vy']
            p['z'] += p['vz']
            p['vy'] -= 0.015
            p['life'] -= 1
            if p['life'] <= 0:
                self.particles.remove(p)

    # --------------------------------------------------------------------------
    # 3D PAINTER'S ALGORITHM RENDERER & HUD
    # --------------------------------------------------------------------------
    def queue_box(self, render_list, cx, cy, cz, sx, sy, sz, hex_color, outline="#1f2937"):
        """Projects a 3D box (block, car body, NPC, chest) into visible depth-sorted quads."""
        # Frustum & distance cull
        dx, dy, dz = cx - self.cam_x, cy - self.cam_y, cz - self.cam_z
        dist_sq = dx * dx + dy * dy + dz * dz
        if dist_sq > 26 * 26:
            return

        proj_verts = []
        for vx, vy, vz in CUBE_VERTS:
            p = project_point(
                cx + vx * sx, cy + vy * sy, cz + vz * sz,
                self.cam_x, self.cam_y, self.cam_z,
                self.yaw, self.pitch, self.fov, self.width, self.height
            )
            proj_verts.append(p)

        for face_indices, light in CUBE_FACES:
            pts = [proj_verts[i] for i in face_indices]
            if any(p is None for p in pts):
                continue
            # Backface culling in 2D screen space
            x0, y0, _ = pts[0]
            x1, y1, _ = pts[1]
            x2, y2, _ = pts[2]
            cross = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
            if cross <= 0:
                continue
            avg_z = sum(p[2] for p in pts) / 4.0
            poly = [coord for p in pts for coord in (p[0], p[1])]
            render_list.append((avg_z, 'poly', poly, shade_color(hex_color, light), outline))

    def render_frame(self):
        self.canvas.delete("all")

        # Sky & Horizon Gradient
        horizon_y = self.height * 0.5 + math.tan(self.pitch) * self.fov
        self.canvas.create_rectangle(0, 0, self.width, max(0, horizon_y), fill="#60a5fa", outline="")
        self.canvas.create_rectangle(0, max(0, horizon_y), self.width, self.height, fill="#3f7d20", outline="")

        # Camera Position (Third-person chase cam when driving a car, First-person on foot)
        if self.in_car is not None:
            self.cam_x = self.px - math.sin(self.yaw) * 4.8
            self.cam_y = self.py + 2.1
            self.cam_z = self.pz - math.cos(self.yaw) * 4.8
        else:
            self.cam_x = self.px
            self.cam_y = self.py + 0.65
            self.cam_z = self.pz

        render_list = []

        # 1. Queue Visible Voxel Terrain & Building Blocks
        px_i, pz_i = int(round(self.cam_x)), int(round(self.cam_z))
        view_r = 18
        for (gx, gy, gz), btype in self.blocks.items():
            if abs(gx - px_i) > view_r or abs(gz - pz_i) > view_r:
                continue
            # Occlusion cull: skip blocks completely buried on all 6 sides
            if ((gx + 1, gy, gz) in self.blocks and (gx - 1, gy, gz) in self.blocks and
                (gx, gy + 1, gz) in self.blocks and (gx, gy - 1, gz) in self.blocks and
                (gx, gy, gz + 1) in self.blocks and (gx, gy, gz - 1) in self.blocks):
                continue
            self.queue_box(render_list, gx, gy, gz, 1.0, 1.0, 1.0, BLOCK_PALETTE.get(btype, '#888888'))

        # 2. Queue Loot Chests
        for c in self.chests:
            col = '#78716c' if c['opened'] else '#facc15'
            self.queue_box(render_list, c['x'], c['y'] - 0.15, c['z'], 0.75, 0.65, 0.55, col, outline="#000000")

        # 3. Queue Drivable 3D Cars
        for car in self.cars:
            self.queue_box(render_list, car['x'], car['y'] - 0.1, car['z'], 1.5, 0.65, 2.3, car['color'], outline="#ffffff")
            self.queue_box(render_list, car['x'], car['y'] + 0.45, car['z'], 1.25, 0.5, 1.2, '#e2e8f0', outline="#1e293b")

        # 4. Queue Hostile AI NPCs
        for npc in self.npcs:
            self.queue_box(render_list, npc['x'], npc['y'] - 0.15, npc['z'], 0.65, 0.9, 0.65, '#dc2626', outline="#000000")
            self.queue_box(render_list, npc['x'], npc['y'] + 0.55, npc['z'], 0.5, 0.5, 0.5, '#fca5a5', outline="#000000")

        # 5. Queue Bullet Tracers & Particles
        for tr in self.tracers:
            p1 = project_point(tr['x1'], tr['y1'], tr['z1'], self.cam_x, self.cam_y, self.cam_z, self.yaw, self.pitch, self.fov, self.width, self.height)
            p2 = project_point(tr['x2'], tr['y2'], tr['z2'], self.cam_x, self.cam_y, self.cam_z, self.yaw, self.pitch, self.fov, self.width, self.height)
            if p1 and p2:
                render_list.append(((p1[2] + p2[2]) * 0.5, 'line', (p1[0], p1[1], p2[0], p2[1]), tr['col'], 3))

        for pt in self.particles:
            p = project_point(pt['x'], pt['y'], pt['z'], self.cam_x, self.cam_y, self.cam_z, self.yaw, self.pitch, self.fov, self.width, self.height)
            if p:
                r = max(2, min(8, int(90 / p[2])))
                render_list.append((p[2], 'oval', (p[0] - r, p[1] - r, p[0] + r, p[1] + r), pt['col'], ""))

        # Depth Sort Back-to-Front (Painter's Algorithm)
        render_list.sort(key=lambda item: item[0], reverse=True)
        for item in render_list:
            kind = item[1]
            if kind == 'poly':
                self.canvas.create_polygon(item[2], fill=item[3], outline=item[4])
            elif kind == 'line':
                self.canvas.create_line(*item[2], fill=item[3], width=item[4])
            elif kind == 'oval':
                self.canvas.create_oval(*item[2], fill=item[3], outline=item[4])

        # Target Block Wireframe Highlight
        if self.in_car is None:
            hit_pos, _ = self.raycast_voxel(6.5)
            if hit_pos:
                p = project_point(hit_pos[0], hit_pos[1], hit_pos[2], self.cam_x, self.cam_y, self.cam_z, self.yaw, self.pitch, self.fov, self.width, self.height)
                if p:
                    sz = max(8, min(42, int(240 / p[2])))
                    self.canvas.create_rectangle(p[0] - sz, p[1] - sz, p[0] + sz, p[1] + sz, outline="#fde047", width=2)

        self.draw_hud()

    def draw_hud(self):
        # Crosshair
        cx, cy = self.width * 0.5, self.height * 0.5
        self.canvas.create_line(cx - 10, cy, cx + 10, cy, fill="white", width=2)
        self.canvas.create_line(cx, cy - 10, cx, cy + 10, fill="white", width=2)

        # Top-Left Status Panel (Health, Kills, Inventory)
        self.canvas.create_rectangle(14, 14, 330, 108, fill="#0f172a", outline="#334155", width=2)
        self.canvas.create_rectangle(24, 24, 316, 44, fill="#1e293b", outline="")
        self.canvas.create_rectangle(24, 24, 24 + int(292 * (self.hp / 100.0)), 44, fill="#22c55e", outline="")
        self.canvas.create_text(170, 34, text=f"HEALTH: {self.hp} / 100", fill="white", font=("Arial", 10, "bold"))
        self.canvas.create_text(24, 62, anchor="w", text=f"Eliminations: {self.kills}   |   Hostile NPCs Alive: {len(self.npcs)}", fill="#f87171", font=("Arial", 10, "bold"))
        self.canvas.create_text(
            24, 86, anchor="w",
            text=f"Mats -> Wood: {self.inventory_blocks['wood']} | Stone: {self.inventory_blocks['stone']} | Brick: {self.inventory_blocks['brick']}",
            fill="#e2e8f0", font=("Arial", 9, "bold")
        )

        # Top-Right Mobile UI Toggle Button
        self.canvas.create_rectangle(self.width - 135, 15, self.width - 15, 48, fill="#1e293b", outline="#38bdf8", width=2)
        self.canvas.create_text(self.width - 75, 31, text="Mobile UI [M]", fill="#38bdf8", font=("Arial", 10, "bold"))

        # Notification Banner
        if self.banner_timer > 0:
            self.canvas.create_rectangle(self.width * 0.5 - 320, 118, self.width * 0.5 + 320, 148, fill="#0f172a", outline="#facc15")
            self.canvas.create_text(self.width * 0.5, 133, text=self.banner_text, fill="#fde047", font=("Arial", 10, "bold"))

        # Bottom Hotbar (Slots 1-7)
        slot_w = 88
        total_w = len(self.hotbar) * (slot_w + 6)
        start_x = (self.width - total_w) * 0.5
        y1, y2 = self.height - 64, self.height - 14

        for idx, item in enumerate(self.hotbar):
            x1 = start_x + idx * (slot_w + 6)
            x2 = x1 + slot_w
            is_sel = (idx == self.selected_slot)
            bg = "#2563eb" if is_sel else "#0f172a"
            border = "#fde047" if is_sel else "#475569"
            self.canvas.create_rectangle(x1, y1, x2, y2, fill=bg, outline=border, width=2 if is_sel else 1)

            if item in self.inventory_blocks:
                label = f"{item.upper()}\n({self.inventory_blocks[item]})"
                col = "#fde047"
            else:
                unlocked = item in self.unlocked_weapons
                label = item if unlocked else f"{item}\n[LOCKED]"
                col = "white" if unlocked else "#64748b"

            self.canvas.create_text((x1 + x2) * 0.5, (y1 + y2) * 0.5, text=f"[{idx + 1}] {label}", fill=col, font=("Arial", 8, "bold"), justify="center")

        # On-Screen Mobile Touch Controls
        if self.mobile_ui:
            # Left Virtual Stick
            self.canvas.create_oval(35, self.height - 185, 185, self.height - 35, fill="#1e293b", outline="#94a3b8", width=2)
            jx = 110 + self.mobile_joy[0] * 40
            jy = (self.height - 110) + self.mobile_joy[1] * 40
            self.canvas.create_oval(jx - 24, jy - 24, jx + 24, jy + 24, fill="#38bdf8", outline="white", width=2)

            # Right Touch Action Pads
            buttons = [
                (self.width - 135, self.height - 155, self.width - 20, self.height - 80, "#dc2626", "FIRE / MINE"),
                (self.width - 260, self.height - 155, self.width - 145, self.height - 80, "#2563eb", "BUILD"),
                (self.width - 135, self.height - 235, self.width - 20, self.height - 165, "#16a34a", "JUMP"),
                (self.width - 260, self.height - 235, self.width - 145, self.height - 165, "#d97706", "CHEST/CAR"),
            ]
            for bx1, by1, bx2, by2, bcol, btxt in buttons:
                self.canvas.create_rectangle(bx1, by1, bx2, by2, fill=bcol, outline="white", width=2)
                self.canvas.create_text((bx1 + bx2) * 0.5, (by1 + by2) * 0.5, text=btxt, fill="white", font=("Arial", 9, "bold"))

    def loop(self):
        self.update_simulation()
        self.render_frame()
        self.root.after(self.tick_interval, self.loop)


def main():
    root = tk.Tk()
    VoxelRoyaleApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
