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
