"""纯 Python 雪花粒子模拟，不依赖 Qt，便于单测与性能隔离。"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

EDGE_MARGIN = 30.0
BASE_COUNT_PER_1080P = 112.0
REFERENCE_AREA = 1920.0 * 1080.0

DENSITY_CONFIG: dict[str, dict[str, float | str]] = {
    "light": {"label": "轻雪", "factor": 0.52, "speed": 0.90, "size": 0.90, "wind": 0.75},
    "normal": {"label": "落雪", "factor": 1.00, "speed": 1.00, "size": 1.00, "wind": 1.00},
    "heavy": {"label": "风雪", "factor": 1.62, "speed": 1.12, "size": 1.05, "wind": 1.40},
}
DENSITY_ORDER = ("light", "normal", "heavy")
MAX_PARTICLES = 520


def next_density(current: str) -> str:
    if current not in DENSITY_ORDER:
        return "normal"
    return DENSITY_ORDER[(DENSITY_ORDER.index(current) + 1) % len(DENSITY_ORDER)]


@dataclass
class Snowflake:
    x: float
    y: float
    radius: float
    speed: float
    alpha: float
    sway_amp: float
    sway_freq: float
    phase: float
    angle: float
    spin: float
    kind: str  # "crystal" | "soft"
    twinkle_freq: float
    twinkle_phase: float
    depth: float


class SnowField:
    """一块屏幕上的雪场。所有尺寸为逻辑像素，速度单位为 px/s。"""

    def __init__(self, width: float, height: float, density: str = "normal", seed: int | None = None):
        self._rng = random.Random(seed)
        self.width = max(1.0, float(width))
        self.height = max(1.0, float(height))
        self.density = density if density in DENSITY_CONFIG else "normal"
        self.flakes: list[Snowflake] = []
        self.time = 0.0
        # 全局风场相位（每个雪场固定，运动连续自然）
        self._wind_a_phase = self._rng.uniform(0.0, math.tau)
        self._wind_b_phase = self._rng.uniform(0.0, math.tau)
        self._fill()

    # ---- 属性 ----
    @property
    def cfg(self) -> dict[str, float | str]:
        return DENSITY_CONFIG[self.density]

    @property
    def target_count(self) -> int:
        area_ratio = (self.width * self.height) / REFERENCE_AREA
        base = area_ratio * BASE_COUNT_PER_1080P * float(self.cfg["factor"])
        return max(18, min(MAX_PARTICLES, int(round(base))))

    @property
    def wind(self) -> float:
        """随时间的柔和阵风，单位 px/s。"""
        value = 6.5 * math.sin(self.time * 0.23 + self._wind_a_phase) + 4.0 * math.sin(self.time * 0.071 + self._wind_b_phase) + 1.5
        return value * float(self.cfg["wind"])

    # ---- 生成 ----
    def _spawn(self, initial: bool) -> Snowflake:
        rng = self._rng
        cfg = self.cfg
        size_scale = float(cfg["size"])
        speed_scale = float(cfg["speed"])
        depth = rng.random() ** 1.18  # 偏向远景小雪粒，近景大雪粒较少
        radius = (1.5 + 6.0 * (depth ** 1.08)) * size_scale * rng.uniform(0.88, 1.12)
        speed = (27.0 + 64.0 * depth) * speed_scale * rng.uniform(0.86, 1.16)
        alpha = (0.42 + 0.51 * depth) * rng.uniform(0.86, 1.0)
        if radius < 2.2:
            kind = "soft"
        else:
            kind = "crystal" if rng.random() < 0.76 else "soft"
        sway_amp = rng.uniform(7.0, 26.0) * (0.55 + 0.45 * depth)
        sway_freq = rng.uniform(0.16, 0.52)
        if initial:
            x = rng.uniform(-EDGE_MARGIN, self.width + EDGE_MARGIN)
            y = rng.uniform(-EDGE_MARGIN, self.height)
        else:
            x = rng.uniform(-EDGE_MARGIN, self.width + EDGE_MARGIN)
            y = rng.uniform(-EDGE_MARGIN * 1.5, -6.0)
        return Snowflake(
            x=x,
            y=y,
            radius=radius,
            speed=speed,
            alpha=alpha,
            sway_amp=sway_amp,
            sway_freq=sway_freq,
            phase=rng.uniform(0.0, math.tau),
            angle=rng.uniform(0.0, math.tau),
            spin=rng.uniform(-0.65, 0.65) * (0.45 + 0.55 * depth),
            kind=kind,
            twinkle_freq=rng.uniform(0.35, 1.35),
            twinkle_phase=rng.uniform(0.0, math.tau),
            depth=depth,
        )

    def _fill(self) -> None:
        target = self.target_count
        while len(self.flakes) < target:
            self.flakes.append(self._spawn(initial=True))
        if len(self.flakes) > target:
            del self.flakes[target:]

    # ---- 控制 ----
    def resize(self, width: float, height: float) -> None:
        width = max(1.0, float(width))
        height = max(1.0, float(height))
        if abs(width - self.width) < 0.5 and abs(height - self.height) < 0.5:
            return
        self.width, self.height = width, height
        self.flakes.clear()
        self._fill()

    def set_density(self, density: str) -> None:
        if density not in DENSITY_CONFIG or density == self.density:
            return
        old_speed = float(self.cfg["speed"])
        self.density = density
        new_speed = float(self.cfg["speed"])
        ratio = new_speed / old_speed
        for f in self.flakes:
            f.speed *= ratio
        target = self.target_count
        while len(self.flakes) < target:
            self.flakes.append(self._spawn(initial=False))
        if len(self.flakes) > target:
            del self.flakes[target:]

    def step(self, dt: float) -> None:
        """推进模拟；对切后台/休眠造成的超大 dt 做钳制，防止雪花瞬移。"""
        if dt <= 0.0:
            return
        dt = min(float(dt), 0.05)
        self.time += dt
        wind = self.wind
        w = self.width
        h = self.height
        span_x = w + 2.0 * EDGE_MARGIN + 8.0
        min_x = -EDGE_MARGIN - 4.0
        max_x = w + EDGE_MARGIN + 4.0
        bottom = h + EDGE_MARGIN
        tau = math.tau
        for i, f in enumerate(self.flakes):
            f.y += f.speed * dt
            # 摆动项为位移的导数，保证轨迹平滑且不需要重复积分
            sway_dx = f.sway_amp * tau * f.sway_freq * math.cos(tau * f.sway_freq * self.time + f.phase) * dt
            f.x += wind * dt + sway_dx
            f.angle += f.spin * dt
            if f.y > bottom:
                self.flakes[i] = self._spawn(initial=False)
                continue
            if f.x < min_x:
                f.x += span_x
            elif f.x > max_x:
                f.x -= span_x

    def alpha_at(self, f: Snowflake) -> float:
        twinkle = 0.84 + 0.16 * math.sin(math.tau * f.twinkle_freq * self.time + f.twinkle_phase)
        return max(0.0, min(1.0, f.alpha * twinkle))
