"""
Andor camera driver (DL604M, DU420, DU491).
"""

import logging
from typing import Dict, Any, Optional
import numpy as np

from .base import Camera

logger = logging.getLogger(__name__)


class AndorCamera(Camera):
    """Driver for Andor cameras (DL604M, DU420, DU491)."""

    SUPPORTED_MODELS = ['DL604M', 'DU420', 'DU491']

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        self.model = self.config.get('model', 'DL604M')

        if self.model not in self.SUPPORTED_MODELS:
            logger.warning(f"Model {self.model} not in supported list: {self.SUPPORTED_MODELS}")

        self._exposure_time = self.config.get('exposure_time', 0.1)
        self._gain = self.config.get('gain', 1)
        self._target_temperature = self.config.get('temperature', -70)
        self._acquiring = False

    def connect(self) -> None:
        """Connect to the Andor camera."""
        logger.info(f"Connecting to Andor camera: {self.model}")
        # TODO: Initialize Andor SDK
        # Example: from pyandor import andor
        #          self.camera = andor.Andor()
        self._connected = True
        logger.info(f"{self.model} connected")

    def disconnect(self) -> None:
        """Disconnect from the camera."""
        logger.info(f"Disconnecting {self.model}")
        if self._acquiring:
            self.stop_acquisition()
        # TODO: Shutdown Andor SDK
        self._connected = False

    def is_connected(self) -> bool:
        """Check connection status."""
        return self._connected

    def get_info(self) -> Dict[str, Any]:
        """Get camera information."""
        return {
            'model': self.model,
            'exposure_time': self._exposure_time,
            'gain': self._gain,
            'target_temperature': self._target_temperature,
            'acquiring': self._acquiring,
        }

    def set_exposure(self, exposure_time: float) -> None:
        """
        Set exposure time.

        Args:
            exposure_time: Exposure time in seconds
        """
        if not self._connected:
            raise RuntimeError("Device not connected")

        self._exposure_time = exposure_time
        logger.info(f"Exposure time set to {exposure_time} s")
        # TODO: Send command to camera

    def set_gain(self, gain: int) -> None:
        """
        Set camera gain.

        Args:
            gain: Gain value (model-dependent range)
        """
        if not self._connected:
            raise RuntimeError("Device not connected")

        self._gain = gain
        logger.info(f"Gain set to {gain}")
        # TODO: Send command to camera

    def set_temperature(self, temperature: float) -> None:
        """
        Set target temperature.

        Args:
            temperature: Target temperature in °C
        """
        if not self._connected:
            raise RuntimeError("Device not connected")

        self._target_temperature = temperature
        logger.info(f"Target temperature set to {temperature}°C")
        # TODO: Send command to cooler

    def get_temperature(self) -> float:
        """Get current CCD temperature."""
        if not self._connected:
            raise RuntimeError("Device not connected")

        # TODO: Read actual temperature
        return self._target_temperature  # Stub

    def acquire_image(self) -> np.ndarray:
        """
        Acquire single image.

        Returns:
            2D numpy array with image data
        """
        if not self._connected:
            raise RuntimeError("Device not connected")

        logger.info("Acquiring single image")

        # TODO: Trigger acquisition and read data
        # Stub: return fake image
        height, width = 512, 512
        image = np.random.poisson(100, (height, width)).astype(np.uint16)

        return image

    def start_acquisition(self) -> None:
        """Start continuous acquisition mode."""
        if not self._connected:
            raise RuntimeError("Device not connected")

        logger.info("Starting continuous acquisition")
        self._acquiring = True
        # TODO: Start acquisition loop

    def stop_acquisition(self) -> None:
        """Stop continuous acquisition mode."""
        if not self._connected:
            raise RuntimeError("Device not connected")

        logger.info("Stopping acquisition")
        self._acquiring = False
        # TODO: Stop acquisition loop

    def is_acquiring(self) -> bool:
        """Check if camera is currently acquiring."""
        return self._acquiring
