import pygame
import math
import random
import sys
import struct
import json
import os

# Initialize Pygame core and audio modules
pygame.init()
pygame.mixer.init(frequency=22050, size=-16, channels=2, buffer=512)
pygame.joystick.init()

# Screen Dimensions & Display Setup
SCREEN_WIDTH = 1000
SCREEN_HEIGHT = 700
FPS = 60

# Colors (RGB)
COLOR_BG = (28, 32, 40)
COLOR_ROAD = (45, 50, 58)
COLOR_GRASS_LIGHT = (34, 139, 34)
COLOR_GRASS_DARK = (28, 115, 28)
COLOR_KERB_RED = (210, 45, 45)
COLOR_KERB_WHITE = (240, 240, 240)
COLOR_LANE_MARKER = (235, 210, 52)
COLOR_WHITE = (255, 255, 255)
COLOR_BLACK = (0, 0, 0)
COLOR_CYAN = (0, 235, 255)
COLOR_ORANGE = (255, 140, 0)
COLOR_RED = (255, 50, 50)
COLOR_GREEN = (50, 255, 100)
COLOR_HUD_BG = (15, 20, 28, 200)

# Game Physics Defaults
BASE_SPEED = 5.0
MAX_SPEED = 22.0
ACCELERATION = 0.35
BRAKE_FORCE = 0.5
DECELERATION = 0.15
STEER_SPEED = 4.2
DRIFT_FRICTION = 0.92

class SoundSynth:
    """Procedural audio synthesizer using bytearray buffers to avoid external WAV dependency."""
    @staticmethod
    def generate_sound(freq=440, duration=0.15, volume=0.3, wave_type="sine"):
        sample_rate = 22050
        num_samples = int(sample_rate * duration)
        buf = bytearray()
        for i in range(num_samples):
            t = float(i) / sample_rate
            if wave_type == "sine":
                val = math.sin(2 * math.pi * freq * t)
            elif wave_type == "square":
                val = 1.0 if math.sin(2 * math.pi * freq * t) > 0 else -1.0
            elif wave_type == "saw":
                val = 2.0 * (t * freq - math.floor(0.5 + t * freq))
            elif wave_type == "noise":
                val = random.uniform(-1.0, 1.0)
            else:
                val = 0.0

            # Simple envelope to smooth start and end
            env = 1.0 - (i / num_samples)
            sample = int(val * volume * env * 32767)
            sample = max(-32768, min(32767, sample))
            buf.extend(struct.pack("<h", sample))

        try:
            return pygame.mixer.Sound(buffer=bytes(buf))
        except Exception:
            return None

# Pre-generate procedural sound effects
SND_BOOST = SoundSynth.generate_sound(880, 0.3, 0.4, "saw")
SND_CRASH = SoundSynth.generate_sound(120, 0.4, 0.6, "noise")
SND_COIN = SoundSynth.generate_sound(1200, 0.12, 0.3, "sine")
SND_SKID = SoundSynth.generate_sound(300, 0.1, 0.15, "noise")

class ControllerManager:
    """Handles gamepad/joystick connections, mapping, and smooth analog normalization."""
    def __init__(self):
        self.joystick = None
        self.device_name = "Keyboard & Mouse"
        self.refresh_joysticks()

    def refresh_joysticks(self):
        count = pygame.joystick.get_count()
        if count > 0:
            self.joystick = pygame.joystick.Joystick(0)
            self.joystick.init()
            self.device_name = self.joystick.get_name()
        else:
            self.joystick = None
            self.device_name = "Keyboard Control"

    def get_inputs(self):
        """
        Returns normalized control dictionary:
        steer: float (-1.0 to 1.0)
        throttle: float (0.0 to 1.0)
        brake: float (0.0 to 1.0)
        boost: bool
        drift: bool
        """
        steer = 0.0
        throttle = 0.0
        brake = 0.0
        boost = False
        drift = False

        # Keyboard fallback polling
        keys = pygame.key.get_pressed()
        if keys[pygame.K_LEFT] or keys[pygame.K_a]:
            steer -= 1.0
        if keys[pygame.K_RIGHT] or keys[pygame.K_d]:
            steer += 1.0
        if keys[pygame.K_UP] or keys[pygame.K_w]:
            throttle += 1.0
        if keys[pygame.K_DOWN] or keys[pygame.K_s]:
            brake += 1.0
        if keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT] or keys[pygame.K_j]:
            boost = True
        if keys[pygame.K_SPACE] or keys[pygame.K_k]:
            drift = True

        # Gamepad Analog Joystick Overrides
        if self.joystick:
            try:
                # Axis 0: Left Stick Horizontal
                axis_x = self.joystick.get_axis(0)
                if abs(axis_x) > 0.15:  # Deadzone check
                    steer = axis_x

                # Axis 1 or Triggers for Acceleration/Brake
                # Right Trigger (Axis 5 or 2 depending on controller driver)
                num_axes = self.joystick.get_num_axes()

                # Check Face Buttons (A / X / Triggers)
                if self.joystick.get_button(0):  # A / Cross
                    throttle = 1.0
                if self.joystick.get_button(1):  # B / Circle
                    brake = 1.0
                if self.joystick.get_button(2) or self.joystick.get_button(5):  # X or RB
                    boost = True
                if self.joystick.get_button(3) or self.joystick.get_button(4):  # Y or LB
                    drift = True

                # Axis based trigger parsing (Xbox/PS4 Triggers: -1 to 1 or 0 to 1)
                if num_axes >= 6:
                    rt = self.joystick.get_axis(5)
                    lt = self.joystick.get_axis(4)
                    if rt > -0.8:
                        throttle = max(throttle, (rt + 1.0) / 2.0)
                    if lt > -0.8:
                        brake = max(brake, (lt + 1.0) / 2.0)

                # D-Pad (Hat switch) fallback
                if self.joystick.get_numhats() > 0:
                    hat = self.joystick.get_hat(0)
                    if hat[0] != 0:
                        steer = float(hat[0])
                    if hat[1] > 0:
                        throttle = 1.0
                    elif hat[1] < 0:
                        brake = 1.0

            except Exception:
                pass

        # Clamp steering
        steer = max(-1.0, min(1.0, steer))
        throttle = max(0.0, min(1.0, throttle))
        brake = max(0.0, min(1.0, brake))

        return {
            "steer": steer,
            "throttle": throttle,
            "brake": brake,
            "boost": boost,
            "drift": drift
        }

class Particle:
    """Visual particles for tire smoke, nitro flames, and collision sparks."""
    def __init__(self, x, y, vx, vy, color, size, lifetime, fade=True):
        self.x = x
        self.y = y
        self.vx = vx
        self.vy = vy
        self.color = color
        self.size = size
        self.max_lifetime = lifetime
        self.lifetime = lifetime
        self.fade = fade

    def update(self):
        self.x += self.vx
        self.y += self.vy
        self.lifetime -= 1
        if self.fade and self.size > 0.2:
            self.size -= 0.05

    def draw(self, surface, camera_y=0):
        if self.lifetime <= 0:
            return
        alpha = int((self.lifetime / self.max_lifetime) * 255) if self.fade else 255
        s = pygame.Surface((int(self.size * 2), int(self.size * 2)), pygame.SRCALPHA)
        col = (*self.color[:3], max(0, min(255, alpha)))
        pygame.draw.circle(s, col, (int(self.size), int(self.size)), int(self.size))
        surface.blit(s, (int(self.x - self.size), int(self.y - camera_y - self.size)))

class SkidMark:
    """Persistent tire tracks left when drifting or heavy braking."""
    def __init__(self, x1, y1, x2, y2, alpha=150):
        self.x1, self.y1 = x1, y1
        self.x2, self.y2 = x2, y2
        self.alpha = alpha

    def draw(self, surface, camera_y):
        if self.alpha <= 0:
            return
        s = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        color = (20, 20, 20, int(self.alpha))
        pygame.draw.line(s, color, (self.x1, self.y1 - camera_y), (self.x2, self.y2 - camera_y), 4)
        surface.blit(s, (0, 0))

def draw_vehicle(surface, x, y, angle, width, length, primary_color, secondary_color=(30, 30, 30), is_player=False):
    """Draws a stylized high-detail top-down racing car on a surface."""
    car_surf = pygame.Surface((width + 20, length + 20), pygame.SRCALPHA)
    cx, cy = (width + 20) // 2, (length + 20) // 2

    # Wheels
    wheel_w, wheel_l = 6, 12
    pygame.draw.rect(car_surf, (10, 10, 10), (cx - width//2 - 2, cy - length//2 + 6, wheel_w, wheel_l), border_radius=2)
    pygame.draw.rect(car_surf, (10, 10, 10), (cx + width//2 - wheel_w + 2, cy - length//2 + 6, wheel_w, wheel_l), border_radius=2)
    pygame.draw.rect(car_surf, (10, 10, 10), (cx - width//2 - 2, cy + length//2 - 18, wheel_w, wheel_l), border_radius=2)
    pygame.draw.rect(car_surf, (10, 10, 10), (cx + width//2 - wheel_w + 2, cy + length//2 - 18, wheel_w, wheel_l), border_radius=2)

    # Car Chassis Body
    body_rect = pygame.Rect(cx - width//2, cy - length//2, width, length)
    pygame.draw.rect(car_surf, primary_color, body_rect, border_radius=8)

    # Center Racing Stripe
    pygame.draw.rect(car_surf, secondary_color, (cx - 3, cy - length//2, 6, length), border_radius=2)

    # Windshield and Windows
    glass_color = (20, 40, 60, 220)
    pygame.draw.rect(car_surf, glass_color, (cx - width//2 + 4, cy - length//4, width - 8, length//4), border_radius=4)
    pygame.draw.rect(car_surf, glass_color, (cx - width//2 + 5, cy + 4, width - 10, length//5), border_radius=3)

    # Headlights
    pygame.draw.circle(car_surf, (255, 255, 200), (cx - width//2 + 5, cy - length//2 + 3), 3)
    pygame.draw.circle(car_surf, (255, 255, 200), (cx + width//2 - 5, cy - length//2 + 3), 3)

    # Tail Lights
    pygame.draw.circle(car_surf, (255, 30, 30), (cx - width//2 + 5, cy + length//2 - 3), 3)
    pygame.draw.circle(car_surf, (255, 30, 30), (cx + width//2 - 5, cy + length//2 - 3), 3)

    # Rotate Vehicle according to orientation angle
    rotated_surf = pygame.transform.rotate(car_surf, -angle)
    new_rect = rotated_surf.get_rect(center=(int(x), int(y)))
    surface.blit(rotated_surf, new_rect.topleft)

class PlayerCar:
    """Player vehicle with inertia, steering dynamics, boost, health, and collision box."""
    def __init__(self, x, y):
        self.start_x = x
        self.start_y = y
        self.reset()

    def reset(self):
        self.x = self.start_x
        self.y = self.start_y
        self.vx = 0.0
        self.vy = 0.0
        self.angle = 0.0  # 0 degrees = pointing straight UP (-Y)
        self.speed = 0.0
        self.max_speed = MAX_SPEED
        self.health = 100
        self.nitro_fuel = 100.0
        self.width = 32
        self.length = 58
        self.score = 0
        self.is_drifting = False

    def update(self, inputs, particles, skidmarks):
        steer_in = inputs["steer"]
        throttle_in = inputs["throttle"]
        brake_in = inputs["brake"]
        boost_in = inputs["boost"]
        drift_in = inputs["drift"]

        # Boost multiplier handling
        effective_max_speed = self.max_speed
        if boost_in and self.nitro_fuel > 2.0:
            effective_max_speed *= 1.35
            self.nitro_fuel -= 0.6
            # Spawn Exhaust Flame Particles
            rad = math.radians(self.angle + 90)
            ex_x = self.x - math.cos(rad) * (self.length / 2)
            ex_y = self.y - math.sin(rad) * (self.length / 2)
            particles.append(Particle(ex_x, ex_y, random.uniform(-1, 1), random.uniform(2, 5), COLOR_CYAN, random.randint(4, 7), 15))
            if SND_BOOST and random.random() < 0.2:
                SND_BOOST.play()
        else:
            if self.nitro_fuel < 100.0:
                self.nitro_fuel += 0.15  # Slowly recharge nitro

        # Engine acceleration / Braking physics
        if throttle_in > 0:
            self.speed += ACCELERATION * throttle_in
        elif brake_in > 0:
            self.speed -= BRAKE_FORCE * brake_in
        else:
            if self.speed > 0:
                self.speed -= DECELERATION
            elif self.speed < 0:
                self.speed += DECELERATION

        # Clamp speed limits
        self.speed = max(-BASE_SPEED, min(effective_max_speed, self.speed))

        # Steering Physics & Drifting
        if abs(self.speed) > 0.5:
            turn_dir = 1.0 if self.speed >= 0 else -1.0
            steer_angle = steer_in * STEER_SPEED * turn_dir * (0.65 + 0.35 * (1.0 - (abs(self.speed) / (effective_max_speed * 1.5))))
            self.angle += steer_angle

            # Check Drifting condition
            if (drift_in or (abs(steer_in) > 0.75 and self.speed > 10.0)):
                self.is_drifting = True
                rad = math.radians(self.angle + 90)
                # Spawn skidmarks and smoke
                rx = self.x - math.cos(rad) * 15
                ry = self.y - math.sin(rad) * 15
                skidmarks.append(SkidMark(self.x, self.y, rx, ry, alpha=120))
                particles.append(Particle(self.x, self.y, random.uniform(-1, 1), random.uniform(-1, 1), (220, 220, 220), random.randint(3, 6), 20))
                if SND_SKID and random.random() < 0.1:
                    SND_SKID.play()
            else:
                self.is_drifting = False

        # Calculate directional velocity vectors
        rad = math.radians(self.angle - 90)
        target_vx = math.cos(rad) * self.speed
        target_vy = math.sin(rad) * self.speed

        # Apply drift sideways slide momentum
        drift_factor = 0.85 if self.is_drifting else 0.2
        self.vx = self.vx * drift_factor + target_vx * (1.0 - drift_factor)
        self.vy = self.vy * drift_factor + target_vy * (1.0 - drift_factor)

        # Update absolute map position
        self.x += self.vx
        self.y += self.vy

        # Score increments with forward distance driven
        if self.vy < 0:
            self.score += int(abs(self.vy) * 0.5)

    def get_rect(self):
        return pygame.Rect(self.x - self.width//2, self.y - self.length//2, self.width, self.length)

    def draw(self, surface, camera_y):
        draw_vehicle(surface, self.x, self.y - camera_y, self.angle, self.width, self.length, COLOR_CYAN, COLOR_ORANGE, is_player=True)

class TrafficCar:
    """AI vehicle driving down or up the highway lanes."""
    def __init__(self, x, y, speed, color):
        self.x = x
        self.y = y
        self.speed = speed
        self.color = color
        self.width = 30
        self.length = 54
        self.angle = 0  # Driving down highway (-Y direction)

    def update(self):
        self.y += self.speed

    def get_rect(self):
        return pygame.Rect(self.x - self.width//2, self.y - self.length//2, self.width, self.length)

    def draw(self, surface, camera_y):
        draw_vehicle(surface, self.x, self.y - camera_y, self.angle, self.width, self.length, self.color, (20, 20, 20))

class Pickup:
    """Collectibles: Gold Coins and Repair Kits."""
    def __init__(self, x, y, item_type="coin"):
        self.x = x
        self.y = y
        self.item_type = item_type
        self.radius = 14
        self.collected = False
        self.anim_offset = random.uniform(0, 6.28)

    def get_rect(self):
        return pygame.Rect(self.x - self.radius, self.y - self.radius, self.radius * 2, self.radius * 2)

    def draw(self, surface, camera_y):
        if self.collected:
            return
        bob = math.sin(pygame.time.get_ticks() * 0.008 + self.anim_offset) * 4
        render_y = int(self.y - camera_y + bob)

        if self.item_type == "coin":
            pygame.draw.circle(surface, (255, 215, 0), (int(self.x), render_y), self.radius)
            pygame.draw.circle(surface, (200, 160, 0), (int(self.x), render_y), self.radius - 3)
            font = pygame.font.SysFont("arial", 14, bold=True)
            txt = font.render("$", True, COLOR_BLACK)
            surface.blit(txt, txt.get_rect(center=(int(self.x), render_y)))
        elif self.item_type == "repair":
            pygame.draw.circle(surface, (50, 220, 100), (int(self.x), render_y), self.radius)
            pygame.draw.rect(surface, COLOR_WHITE, (int(self.x) - 2, render_y - 7, 4, 14))
            pygame.draw.rect(surface, COLOR_WHITE, (int(self.x) - 7, render_y - 2, 14, 4))

class Track:
    """Infinite procedural highway road system with grass borders and kerbs."""
    def __init__(self):
        self.road_width = 440
        self.road_left = (SCREEN_WIDTH - self.road_width) // 2
        self.road_right = self.road_left + self.road_width
        self.lanes = 4
        self.lane_width = self.road_width // self.lanes

    def get_lane_center(self, lane_idx):
        return self.road_left + lane_idx * self.lane_width + self.lane_width // 2

    def draw(self, surface, camera_y):
        # Fill Background Grass
        surface.fill(COLOR_GRASS_DARK)

        # Draw Asphalt Road Surface
        road_rect = pygame.Rect(self.road_left, 0, self.road_width, SCREEN_HEIGHT)
        pygame.draw.rect(surface, COLOR_ROAD, road_rect)

        # Draw Outer Red/White Kerbs
        kerb_w = 12
        stripe_h = 40
        start_i = int(camera_y // stripe_h) - 1
        for i in range(start_i, start_i + (SCREEN_HEIGHT // stripe_h) + 3):
            y_pos = i * stripe_h - camera_y
            col = COLOR_KERB_RED if i % 2 == 0 else COLOR_KERB_WHITE
            pygame.draw.rect(surface, col, (self.road_left - kerb_w, y_pos, kerb_w, stripe_h))
            pygame.draw.rect(surface, col, (self.road_right, y_pos, kerb_w, stripe_h))

        # Draw Dashed Lane Markers
        dash_h = 30
        gap_h = 25
        total_period = dash_h + gap_h
        start_j = int(camera_y // total_period) - 1
        for lane in range(1, self.lanes):
            lx = self.road_left + lane * self.lane_width
            for j in range(start_j, start_j + (SCREEN_HEIGHT // total_period) + 3):
                ly = j * total_period - camera_y
                pygame.draw.line(surface, COLOR_LANE_MARKER, (lx, ly), (lx, ly + dash_h), 4)

class HUD:
    """Renders dashboard gauges, speedometers, controller state, and game telemetry."""
    def __init__(self):
        self.font_large = pygame.font.SysFont("arial", 28, bold=True)
        self.font_medium = pygame.font.SysFont("arial", 20, bold=True)
        self.font_small = pygame.font.SysFont("arial", 14)

    def draw(self, surface, player, controller_name, high_score):
        # Draw Top Stats Bar
        hud_panel = pygame.Surface((SCREEN_WIDTH, 60), pygame.SRCALPHA)
        hud_panel.fill(COLOR_HUD_BG)
        surface.blit(hud_panel, (0, 0))

        # Score & High Score
        score_text = self.font_medium.render(f"SCORE: {player.score}", True, COLOR_WHITE)
        high_text = self.font_medium.render(f"HIGH: {high_score}", True, COLOR_LANE_MARKER)
        surface.blit(score_text, (20, 15))
        surface.blit(high_text, (180, 15))

        # Active Controller Device Status
        ctrl_txt = self.font_small.render(f"Input Device: {controller_name}", True, COLOR_CYAN)
        surface.blit(ctrl_txt, (SCREEN_WIDTH - 240, 10))

        # Nitro Gauge
        pygame.draw.rect(surface, (50, 50, 50), (SCREEN_WIDTH - 240, 32, 120, 14), border_radius=4)
        nitro_fill = max(0, int((player.nitro_fuel / 100.0) * 120))
        pygame.draw.rect(surface, COLOR_CYAN, (SCREEN_WIDTH - 240, 32, nitro_fill, 14), border_radius=4)
        nitro_lbl = self.font_small.render("BOOST", True, COLOR_WHITE)
        surface.blit(nitro_lbl, (SCREEN_WIDTH - 115, 30))

        # Health Bar Gauge
        pygame.draw.rect(surface, (50, 50, 50), (380, 20, 150, 18), border_radius=5)
        health_fill = max(0, int((player.health / 100.0) * 150))
        h_color = COLOR_GREEN if player.health > 50 else (COLOR_ORANGE if player.health > 25 else COLOR_RED)
        pygame.draw.rect(surface, h_color, (380, 20, health_fill, 18), border_radius=5)
        h_lbl = self.font_small.render(f"ARMOR {player.health}%", True, COLOR_WHITE)
        surface.blit(h_lbl, (415, 21))

        # Circular Speedometer (Bottom Right Display)
        sp_cx, sp_cy = SCREEN_WIDTH - 80, SCREEN_HEIGHT - 80
        pygame.draw.circle(surface, (15, 20, 28, 220), (sp_cx, sp_cy), 55)
        pygame.draw.circle(surface, COLOR_CYAN, (sp_cx, sp_cy), 55, 3)

        speed_kmh = int(abs(player.speed) * 12)
        spd_txt = self.font_large.render(str(speed_kmh), True, COLOR_WHITE)
        unit_txt = self.font_small.render("KM/H", True, COLOR_LANE_MARKER)
        surface.blit(spd_txt, spd_txt.get_rect(center=(sp_cx, sp_cy - 8)))
        surface.blit(unit_txt, unit_txt.get_rect(center=(sp_cx, sp_cy + 16)))

        # Analog Stick Visual Hint Overlay (Bottom Left Display)
        ctrl_box = pygame.Rect(20, SCREEN_HEIGHT - 90, 120, 70)
        pygame.draw.rect(surface, (15, 20, 28, 200), ctrl_box, border_radius=8)
        pygame.draw.rect(surface, (60, 70, 85), ctrl_box, 2, border_radius=8)

        # Controller Icon Visualizer
        pygame.draw.circle(surface, COLOR_WHITE, (50, SCREEN_HEIGHT - 55), 18, 2)
        pygame.draw.circle(surface, COLOR_CYAN, (50, SCREEN_HEIGHT - 55), 6)
        hint1 = self.font_small.render("L-Stick: Turn", True, COLOR_WHITE)
        hint2 = self.font_small.render("RT/A: Gas", True, COLOR_WHITE)
        surface.blit(hint1, (75, SCREEN_HEIGHT - 80))
        surface.blit(hint2, (75, SCREEN_HEIGHT - 62))

class GameEngine:
    """Main Game Loop, State Machine, Traffic Generation, and Collisions."""
    def __init__(self):
        self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
        pygame.display.set_caption("Apex Turbo Racer - Smooth Controller Edition")
        self.clock = pygame.time.Clock()

        self.track = Track()
        self.player = PlayerCar(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2)
        self.controller = ControllerManager()
        self.hud = HUD()

        self.state = "MENU"  # States: MENU, PLAYING, PAUSED, GAMEOVER
        self.high_score = self.load_high_score()

        self.traffic = []
        self.pickups = []
        self.particles = []
        self.skidmarks = []

        self.camera_y = 0.0
        self.shake_amount = 0.0

    def load_high_score(self):
        try:
            if os.path.exists("highscore.json"):
                with open("highscore.json", "r") as f:
                    return json.load(f).get("high_score", 0)
        except Exception:
            pass
        return 0

    def save_high_score(self):
        try:
            with open("highscore.json", "w") as f:
                json.dump({"high_score": self.high_score}, f)
        except Exception:
            pass

    def spawn_traffic_and_pickups(self):
        """Dynamically populates road with moving AI traffic cars and gold coins."""
        # Clean up off-screen entities behind camera
        self.traffic = [t for t in self.traffic if t.y < self.player.y + 800 and t.y > self.player.y - 1200]
        self.pickups = [p for p in self.pickups if not p.collected and p.y < self.player.y + 800 and p.y > self.player.y - 1200]

        # Spawn new traffic up ahead
        if len(self.traffic) < 7:
            lane = random.randint(0, self.track.lanes - 1)
            spawn_x = self.track.get_lane_center(lane)
            spawn_y = self.player.y - random.randint(800, 1400)

            # Check spacing with existing traffic
            overlap = any(abs(t.x - spawn_x) < 30 and abs(t.y - spawn_y) < 180 for t in self.traffic)
            if not overlap:
                colors = [(220, 40, 40), (40, 120, 220), (220, 180, 30), (140, 40, 200), (200, 200, 200)]
                speed = random.uniform(-1.0, 3.0)  # Variable lane speeds
                self.traffic.append(TrafficCar(spawn_x, spawn_y, speed, random.choice(colors)))

        # Spawn coins and repair kits
        if len(self.pickups) < 5:
            lane = random.randint(0, self.track.lanes - 1)
            px = self.track.get_lane_center(lane)
            py = self.player.y - random.randint(600, 1200)
            p_type = "repair" if random.random() < 0.2 else "coin"
            self.pickups.append(Pickup(px, py, p_type))

    def check_collisions(self):
        player_rect = self.player.get_rect()

        # Road boundary enforcement (Grass slowdown and damage)
        if self.player.x < self.track.road_left + 15 or self.player.x > self.track.road_right - 15:
            self.player.speed *= 0.94  # Off-road friction drag
            self.shake_amount = min(self.shake_amount + 0.5, 4.0)
            if random.random() < 0.3:
                self.particles.append(Particle(self.player.x, self.player.y, random.uniform(-2, 2), random.uniform(-2, 2), COLOR_GRASS_LIGHT, 4, 15))

        # Traffic Car Collisions
        for t in self.traffic:
            if player_rect.colliderect(t.get_rect()):
                if SND_CRASH:
                    SND_CRASH.play()
                self.shake_amount = 12.0
                self.player.health -= 15
                self.player.speed *= -0.3  # Bounce back

                # Spawn Impact Sparks
                for _ in range(16):
                    self.particles.append(Particle(self.player.x, self.player.y, random.uniform(-6, 6), random.uniform(-6, 6), COLOR_ORANGE, random.randint(3, 6), 25))

                # Push traffic car away
                t.y -= 40
                if self.player.health <= 0:
                    self.state = "GAMEOVER"
                    if self.player.score > self.high_score:
                        self.high_score = self.player.score
                        self.save_high_score()

        # Item Pickups
        for p in self.pickups:
            if not p.collected and player_rect.colliderect(p.get_rect()):
                p.collected = True
                if SND_COIN:
                    SND_COIN.play()
                if p.item_type == "coin":
                    self.player.score += 500
                elif p.item_type == "repair":
                    self.player.health = min(100, self.player.health + 25)

    def run(self):
        while True:
            # Event Handling
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()

                elif event.type in (pygame.JOYDEVICEADDED, pygame.JOYDEVICEREMOVED):
                    self.controller.refresh_joysticks()

                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        if self.state == "PLAYING":
                            self.state = "PAUSED"
                        elif self.state == "PAUSED":
                            self.state = "PLAYING"
                    elif event.key == pygame.K_RETURN:
                        if self.state in ("MENU", "GAMEOVER"):
                            self.player.reset()
                            self.traffic.clear()
                            self.pickups.clear()
                            self.state = "PLAYING"

                elif event.type == pygame.JOYBUTTONDOWN:
                    # Start Button / Menu Toggle on gamepad
                    if event.button in (6, 7, 9, 10):  # Universal Start/Options buttons
                        if self.state == "PLAYING":
                            self.state = "PAUSED"
                        elif self.state == "PAUSED":
                            self.state = "PLAYING"
                        elif self.state in ("MENU", "GAMEOVER"):
                            self.player.reset()
                            self.traffic.clear()
                            self.pickups.clear()
                            self.state = "PLAYING"

            # Update Game State
            if self.state == "PLAYING":
                inputs = self.controller.get_inputs()
                self.player.update(inputs, self.particles, self.skidmarks)

                for t in self.traffic:
                    t.update()

                self.spawn_traffic_and_pickups()
                self.check_collisions()

                # Smooth Camera Tracking (Keep player centered vertically)
                target_cam_y = self.player.y - SCREEN_HEIGHT * 0.7
                self.camera_y += (target_cam_y - self.camera_y) * 0.1

                # Update particles & skidmarks
                for p in self.particles:
                    p.update()
                self.particles = [p for p in self.particles if p.lifetime > 0]

            # Screen Shake Calculation
            cam_offset_x = random.uniform(-self.shake_amount, self.shake_amount) if self.shake_amount > 0 else 0
            cam_offset_y = random.uniform(-self.shake_amount, self.shake_amount) if self.shake_amount > 0 else 0
            if self.shake_amount > 0:
                self.shake_amount *= 0.9

            # RENDER SCENE
            render_surf = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))

            # 1. Draw Track Highway
            self.track.draw(render_surf, self.camera_y)

            # 2. Draw Skid Marks
            for s in self.skidmarks:
                s.draw(render_surf, self.camera_y)

            # 3. Draw Pickups
            for p in self.pickups:
                p.draw(render_surf, self.camera_y)

            # 4. Draw AI Traffic Cars
            for t in self.traffic:
                t.draw(render_surf, self.camera_y)

            # 5. Draw Player Vehicle
            self.player.draw(render_surf, self.camera_y)

            # 6. Draw Particles
            for particle in self.particles:
                particle.draw(render_surf, self.camera_y)

            # Blit main viewport surface onto window display with shake offset
            self.screen.blit(render_surf, (int(cam_offset_x), int(cam_offset_y)))

            # 7. Render UI overlays based on State
            if self.state == "PLAYING":
                self.hud.draw(self.screen, self.player, self.controller.device_name, self.high_score)

            elif self.state == "MENU":
                self.render_menu_overlay("APEX TURBO RACER", "Press ENTER or Controller START to Race", COLOR_CYAN)

            elif self.state == "PAUSED":
                self.render_menu_overlay("GAME PAUSED", "Press ESC or Controller START to Resume", COLOR_LANE_MARKER)

            elif self.state == "GAMEOVER":
                self.render_menu_overlay("VEHICLE DESTROYED", f"Final Score: {self.player.score}  |  Press START/ENTER to Retry", COLOR_RED)

            pygame.display.flip()
            self.clock.tick(FPS)

    def render_menu_overlay(self, title, subtitle, accent_color):
        overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        overlay.fill((10, 14, 22, 220))
        self.screen.blit(overlay, (0, 0))

        font_title = pygame.font.SysFont("arial", 48, bold=True)
        font_sub = pygame.font.SysFont("arial", 22, bold=True)
        font_info = pygame.font.SysFont("arial", 16)

        t_surf = font_title.render(title, True, accent_color)
        s_surf = font_sub.render(subtitle, True, COLOR_WHITE)

        self.screen.blit(t_surf, t_surf.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 - 60)))
        self.screen.blit(s_surf, s_surf.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 + 10)))

        # Controller Connection Status Card
        card_rect = pygame.Rect(SCREEN_WIDTH // 2 - 200, SCREEN_HEIGHT // 2 + 80, 400, 90)
        pygame.draw.rect(self.screen, (25, 32, 45), card_rect, border_radius=10)
        pygame.draw.rect(self.screen, accent_color, card_rect, 2, border_radius=10)

        ctrl_title = font_sub.render(f"Detected: {self.controller.device_name}", True, COLOR_WHITE)
        ctrl_desc1 = font_info.render("Controller: Left Stick/D-Pad (Steer), RT/A (Gas), LT/B (Brake)", True, (180, 190, 205))
        ctrl_desc2 = font_info.render("Keyboard: WASD / Arrow Keys, SPACE (Drift), SHIFT (Nitro)", True, (180, 190, 205))

        self.screen.blit(ctrl_title, ctrl_title.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 + 105)))
        self.screen.blit(ctrl_desc1, ctrl_desc1.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 + 130)))
        self.screen.blit(ctrl_desc2, ctrl_desc2.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 + 150)))

# Main entrypoint execution
if __name__ == "__main__":
    game = GameEngine()
    game.run()# Write your code here :-)
