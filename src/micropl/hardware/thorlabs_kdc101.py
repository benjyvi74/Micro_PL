"""
Thorlabs KDC101 driver for motorized polarizer / TTL shutter.

This driver interfaces with the Thorlabs Kinesis C API via ctypes to control
the KDC101 DC motor controller. It supports positioning, homing, velocity
control, and TTL output for shutter control.

Requirements:
    - Windows OS
    - Thorlabs Kinesis software installed
    - Device connected via USB
"""

import logging
import os
import sys
import time
from ctypes import c_char_p, c_int, c_double, byref, CDLL, POINTER
from typing import Dict, Any, Optional

from .base import MotorizedDevice

logger = logging.getLogger(__name__)


class ThorlabsKDC101(MotorizedDevice):
    """Driver for Thorlabs KDC101 motorized controller."""

    # Default motor parameters for PRM1-Z8 rotation mount
    DEFAULT_STEPS_PER_REV = 1919.64186
    DEFAULT_GBOX_RATIO = 1.0
    DEFAULT_PITCH = 1.0
    POLLING_INTERVAL_MS = 200

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        self.serial_number = self.config.get('serial_number', '27500125')
        self.port = self.config.get('port')

        # Motor parameters (can be overridden in config)
        self.steps_per_rev = self.config.get('steps_per_rev', self.DEFAULT_STEPS_PER_REV)
        self.gbox_ratio = self.config.get('gbox_ratio', self.DEFAULT_GBOX_RATIO)
        self.pitch = self.config.get('pitch', self.DEFAULT_PITCH)

        # Internal state
        self._lib: Optional[CDLL] = None
        self._serial_num_c = None
        self._is_homed = False

    def _load_library(self) -> None:
        """Load the Thorlabs Kinesis DLL."""
        if self._lib is not None:
            return

        kinesis_path = self.config.get('kinesis_path', r"C:\Program Files\Thorlabs\Kinesis")

        try:
            # Add Kinesis directory to DLL search path
            if sys.version_info < (3, 8):
                os.chdir(kinesis_path)
            else:
                os.add_dll_directory(kinesis_path)

            # Load the DLL
            self._lib = CDLL("Thorlabs.MotionControl.KCube.DCServo.dll")
            logger.info("Thorlabs Kinesis DLL loaded successfully")

        except Exception as e:
            logger.error(f"Failed to load Thorlabs Kinesis DLL: {e}")
            raise RuntimeError(f"Could not load Kinesis DLL from {kinesis_path}. "
                             f"Ensure Thorlabs Kinesis is installed.") from e

    def connect(self) -> None:
        """Connect to the KDC101 controller."""
        if self._connected:
            logger.warning("Already connected to KDC101")
            return

        logger.info(f"Connecting to KDC101 (SN: {self.serial_number})")

        try:
            # Load the library
            self._load_library()

            # Convert serial number to c_char_p
            self._serial_num_c = c_char_p(self.serial_number.encode('utf-8'))

            # Build device list
            result = self._lib.TLI_BuildDeviceList()
            if result != 0:
                raise RuntimeError(f"TLI_BuildDeviceList failed with error code {result}")

            # Open the device
            result = self._lib.CC_Open(self._serial_num_c)
            if result != 0:
                raise RuntimeError(f"CC_Open failed with error code {result}")

            # Start polling
            result = self._lib.CC_StartPolling(self._serial_num_c, c_int(self.POLLING_INTERVAL_MS))
            if result != 0:
                logger.warning(f"CC_StartPolling returned {result}")

            # Set motor parameters for unit conversions
            self._lib.CC_SetMotorParamsExt(
                self._serial_num_c,
                c_double(self.steps_per_rev),
                c_double(self.gbox_ratio),
                c_double(self.pitch)
            )

            # Give device time to initialize
            time.sleep(0.5)

            self._connected = True
            logger.info("KDC101 connected successfully")

        except Exception as e:
            logger.error(f"Failed to connect to KDC101: {e}")
            self._connected = False
            raise

    def disconnect(self) -> None:
        """Disconnect from the controller."""
        if not self._connected:
            return

        logger.info("Disconnecting KDC101")

        try:
            if self._lib and self._serial_num_c:
                # Stop polling
                self._lib.CC_StopPolling(self._serial_num_c)

                # Close the device
                self._lib.CC_Close(self._serial_num_c)

            self._connected = False
            self._is_homed = False
            logger.info("KDC101 disconnected")

        except Exception as e:
            logger.error(f"Error during disconnect: {e}")
            self._connected = False

    def is_connected(self) -> bool:
        """Check connection status."""
        return self._connected

    def get_info(self) -> Dict[str, Any]:
        """Get controller information."""
        info = {
            'model': 'KDC101',
            'serial_number': self.serial_number,
            'connected': self._connected,
            'homed': self._is_homed,
            'steps_per_rev': self.steps_per_rev,
            'gbox_ratio': self.gbox_ratio,
            'pitch': self.pitch,
        }

        if self._connected:
            try:
                info['position'] = self.get_position()
            except Exception as e:
                logger.warning(f"Could not read position: {e}")
                info['position'] = None

        return info

    def home(self) -> None:
        """
        Home the motorized controller.

        This moves the device to its home position. The method blocks until
        homing is complete or times out after 60 seconds.
        """
        if not self._connected:
            raise RuntimeError("Device not connected")

        logger.info("Homing KDC101")

        try:
            # Initiate homing
            result = self._lib.CC_Home(self._serial_num_c)
            if result != 0:
                raise RuntimeError(f"CC_Home failed with error code {result}")

            # Wait for homing to complete (with timeout)
            timeout = 60  # seconds
            start_time = time.time()

            while time.time() - start_time < timeout:
                # Check if homing is complete
                time.sleep(0.5)

                # Request status
                self._lib.CC_RequestStatusBits(self._serial_num_c)
                time.sleep(0.1)

                # Get status
                status = self._lib.CC_GetStatusBits(self._serial_num_c)

                # Check if homed (bit 10 = 0x400)
                if status & 0x400:
                    self._is_homed = True
                    logger.info("Homing complete")
                    return

            logger.warning("Homing timeout - assuming complete")
            self._is_homed = True

        except Exception as e:
            logger.error(f"Homing failed: {e}")
            raise

    def move_to(self, position: float) -> None:
        """
        Move to absolute position.

        Args:
            position: Target position in real units (typically degrees for rotation)

        Note:
            The method initiates the move and returns immediately.
            Use wait_for_move() if you need to block until move completes.
        """
        if not self._connected:
            raise RuntimeError("Device not connected")

        if not self._is_homed:
            logger.warning("Device not homed - consider homing first")

        logger.info(f"Moving to position: {position}")

        try:
            # Convert real units to device units
            pos_real = c_double(position)
            pos_dev = c_int()

            self._lib.CC_GetDeviceUnitFromRealValue(
                self._serial_num_c,
                pos_real,
                byref(pos_dev),
                c_int(0)
            )

            logger.debug(f"Position {position} = {pos_dev.value} device units")

            # Set target position
            self._lib.CC_SetMoveAbsolutePosition(self._serial_num_c, pos_dev)
            time.sleep(0.05)

            # Initiate move
            result = self._lib.CC_MoveAbsolute(self._serial_num_c)
            if result != 0:
                raise RuntimeError(f"CC_MoveAbsolute failed with error code {result}")

        except Exception as e:
            logger.error(f"Move failed: {e}")
            raise

    def move_by(self, delta: float) -> None:
        """
        Move by relative amount.

        Args:
            delta: Relative movement in real units
        """
        current = self.get_position()
        target = current + delta
        self.move_to(target)

    def get_position(self) -> float:
        """
        Get current position in real units.

        Returns:
            Current position in real units (typically degrees for rotation)
        """
        if not self._connected:
            raise RuntimeError("Device not connected")

        try:
            # Request position update
            self._lib.CC_RequestPosition(self._serial_num_c)
            time.sleep(0.05)

            # Get position in device units
            dev_pos = c_int(self._lib.CC_GetPosition(self._serial_num_c))

            # Convert to real units
            real_pos = c_double()
            self._lib.CC_GetRealValueFromDeviceUnit(
                self._serial_num_c,
                dev_pos,
                byref(real_pos),
                c_int(0)
            )

            return real_pos.value

        except Exception as e:
            logger.error(f"Failed to read position: {e}")
            raise

    def wait_for_move(self, timeout: float = 30.0) -> bool:
        """
        Wait for current move to complete.

        Args:
            timeout: Maximum time to wait in seconds

        Returns:
            True if move completed, False if timed out
        """
        if not self._connected:
            raise RuntimeError("Device not connected")

        start_time = time.time()

        while time.time() - start_time < timeout:
            # Request status
            self._lib.CC_RequestStatusBits(self._serial_num_c)
            time.sleep(0.05)

            # Get status
            status = self._lib.CC_GetStatusBits(self._serial_num_c)

            # Check if moving (bits 4 and 5)
            is_moving = (status & 0x30) != 0

            if not is_moving:
                return True

            time.sleep(0.1)

        logger.warning("Move timeout")
        return False

    def set_velocity(self, velocity: float) -> None:
        """
        Set movement velocity.

        Args:
            velocity: Velocity in real units per second

        Note:
            This sets the velocity parameters for the device.
            You may need to adjust acceleration as well.
        """
        if not self._connected:
            raise RuntimeError("Device not connected")

        logger.info(f"Setting velocity to {velocity} units/s")

        # Note: Implementing full velocity control requires velocity parameters
        # structure. For now, this is a placeholder.
        logger.warning("set_velocity requires full velocity parameter structure - not yet implemented")

    def set_ttl_output(self, state: bool) -> None:
        """
        Set TTL output state (for shutter control).

        Args:
            state: True for high (5V), False for low (0V)
        """
        if not self._connected:
            raise RuntimeError("Device not connected")

        logger.info(f"Setting TTL output to {'HIGH' if state else 'LOW'}")

        try:
            # Set digital output
            # Mode: 1 = logic level, State: 1 = high, 2 = low
            mode = c_int(1)
            output_state = c_int(1 if state else 2)

            result = self._lib.CC_SetDigitalOutputs(
                self._serial_num_c,
                mode,
                output_state
            )

            if result != 0:
                logger.warning(f"CC_SetDigitalOutputs returned {result}")

        except Exception as e:
            logger.error(f"Failed to set TTL output: {e}")
            raise

    def stop(self) -> None:
        """Stop current movement immediately."""
        if not self._connected:
            raise RuntimeError("Device not connected")

        logger.info("Stopping movement")

        try:
            result = self._lib.CC_StopImmediate(self._serial_num_c)
            if result != 0:
                logger.warning(f"CC_StopImmediate returned {result}")
        except Exception as e:
            logger.error(f"Failed to stop: {e}")
            raise

    def __enter__(self):
        """Context manager entry."""
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.disconnect()
        return False
