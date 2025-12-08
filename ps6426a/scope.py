import ctypes
import numpy as np
from picosdk.ps6000a import ps6000a as ps
from picosdk.PicoDeviceEnums import picoEnum as enums
from picosdk.PicoDeviceStructs import picoStruct as struct
from picosdk.functions import assert_pico_ok
from picosdk.constants import PICO_STATUS
import threading
import enum
import time

class CaptureThread(threading.Thread):
    def __init__(self, group=None, target=None, name=None, args=(), kwargs={}, Verbose=None):
        threading.Thread.__init__(self, group, target, name, args, kwargs)
        self._return = None

    def run(self):
        if self._target is not None:
            self._return = self._target(*self._args, **self._kwargs)

    def join(self, *args):
        threading.Thread.join(self, *args)
        return self._return

class PICO_VOLTAGE(enum.Enum):
    PICO_10MV	= 0
    PICO_20MV 	= 1
    PICO_50MV 	= 2
    PICO_100MV 	= 3
    PICO_200MV 	= 4
    PICO_500MV 	= 5
    PICO_1V 	= 6
    PICO_2V 	= 7
    PICO_5V 	= 8
    PICO_10V 	= 9
    PICO_20V 	= 10

class PICO_CHANNEL(enum.Enum):
    PICO_CHANNEL_A		= 0
    PICO_CHANNEL_B 		= 1
    PICO_CHANNEL_C 		= 2
    PICO_CHANNEL_D 		= 3
    PICO_CHANNEL_AUX	= 1001

class PicoScope6426A():
    def __init__(self):
        self._status 							= {}
        self._scope_handle 						= ctypes.c_int16()
        self._bit_resolution					= enums.PICO_DEVICE_RESOLUTION["PICO_DR_10BIT"]
        
        self._channel_a_active 					= False
        self._channel_a_coupling 				= enums.PICO_COUPLING['PICO_DC']
        self._channel_a_range 					= PICO_VOLTAGE.PICO_20V
        self._channel_a_dc_offset 				= 0.0
        self._channel_a_bandwidth_limit			= enums.PICO_BANDWIDTH_LIMITER['PICO_BW_FULL']

        self._channel_b_active 					= False
        self._channel_b_coupling 				= enums.PICO_COUPLING['PICO_DC']
        self._channel_b_range 					= PICO_VOLTAGE.PICO_20V
        self._channel_b_dc_offset 				= 0.0
        self._channel_b_bandwidth_limit			= enums.PICO_BANDWIDTH_LIMITER['PICO_BW_FULL']

        self._channel_c_active 					= False
        self._channel_c_coupling 				= enums.PICO_COUPLING['PICO_DC']
        self._channel_c_range 					= PICO_VOLTAGE.PICO_20V
        self._channel_c_dc_offset 				= 0.0
        self._channel_c_bandwidth_limit			= enums.PICO_BANDWIDTH_LIMITER['PICO_BW_FULL']

        self._channel_d_active 					= False
        self._channel_d_coupling 				= enums.PICO_COUPLING['PICO_DC']
        self._channel_d_range 					= PICO_VOLTAGE.PICO_20V
        self._channel_d_dc_offset 				= 0.0
        self._channel_d_bandwidth_limit			= enums.PICO_BANDWIDTH_LIMITER['PICO_BW_FULL']

        self._trigger_active					= False
        self._trigger_channel					= enums.PICO_CHANNEL['PICO_TRIGGER_AUX']
        self._trigger_threshold					= 0
        self._trigger_direction					= enums.PICO_THRESHOLD_DIRECTION['PICO_RISING']
        self._trigger_delay 					= 0.0
        self._trigger_auto_trigger_after_us		= 0.0
        self._trigger_info 						= None

        self._timebase 							= None

        self._number_of_captures 				= 1
        self._number_of_samples					= 1
        self._buffer_size 						= 1
        self._pre_trigger_percent				= 0.5
 
        self._downsample_mode					= enums.PICO_RATIO_MODE["PICO_RATIO_MODE_RAW"]
        self._downsample_ratio					= 1

        self._data_a_buffers 					= None
        self._data_b_buffers 					= None
        self._data_c_buffers 					= None
        self._data_d_buffers 					= None
        self._overflow 							= False

        # Streaming mode state
        self._streaming_buffers_a               = None
        self._streaming_buffers_b               = None
        self._streaming_buffers_c               = None
        self._streaming_buffers_d               = None
        self._streaming_buffer_size             = 0
        self._streaming_buffer_count            = 0
        self._streaming_buffer_index            = 0
        self._streaming_sample_interval_ns      = 0.0
        self._streaming_total_samples           = 0

        self.__signal_generator_on				= False
        self.__signal_generator_filter			= False
        self.__signal_generator_frequency		= 0.0
        self.__signal_generator_vpp				= 0.0
        self.__signal_generator_dc_offset		= 0.0
        self.__signal_generator_waveform		= None

        self._status["ps6000aOpenUnit"] 		= ps.ps6000aOpenUnit(ctypes.byref(self._scope_handle), None, self._bit_resolution)
        assert_pico_ok(self._status["ps6000aOpenUnit"])

        self.allocate_data_buffers()
        
        if self.update_available:
            print("FW Update Available")
            print("Updating FW...")
            self.update_fw()
        else:
            print("FW up-to-date!")
    
    def __enter__(self):
        return self

    def __exit__(self, type, value, traceback):
        self.close()
        
    def _update_buffer_size(self):
        self._buffer_size = self.number_of_samples // self.downsample_ratio

    @property
    def update_available(self) -> bool:
        available = ctypes.c_int16()
        self._status['ps6000aCheckForUpdate'] = ps.ps6000aCheckForUpdate(
            self._scope_handle,
            None,
            None,
            ctypes.byref(available)
        )
        assert_pico_ok(self._status['ps6000aCheckForUpdate'])
        return available.value == 1
    
    def update_fw(self):
        self._status = ps.ps6000aStartFirmwareUpdate(
            self._scope_handle,
            None
        )
        assert_pico_ok(self._status['ps6000aStartFirmwareUpdate'])

    @property
    def downsample_ratio(self) -> int:
        return self._downsample_ratio

    @downsample_ratio.setter
    def downsample_ratio(self, ratio):
        self._downsample_ratio 			= ratio
        self._update_buffer_size()

    @property
    def downsample_mode(self):
        return self._downsample_mode

    @downsample_mode.setter
    def downsample_mode(self, mode):
        self._downsample_mode = mode

    @property
    def bit_resolution(self):
        return self._bit_resolution

    @bit_resolution.setter
    def bit_resolution(self, resolution: enums.PICO_DEVICE_RESOLUTION):
        self._status["ps6000aSetDeviceResolution"] = ps.ps6000aSetDeviceResolution(self._scope_handle, resolution)
        assert_pico_ok(self._status["ps6000aSetDeviceResolution"])
        self._bit_resolution = resolution
        self.allocate_data_buffers()

    @property
    def channel_a_active(self):
        return self._channel_a_active

    @channel_a_active.setter
    def channel_a_active(self, active: bool):
        if active:
            self._status["ps6000aSetChannelOn"] = ps.ps6000aSetChannelOn(
                self._scope_handle, 
                PICO_CHANNEL.PICO_CHANNEL_A.value, 
                self._channel_a_coupling, 
                self._channel_a_range.value, 
                self._channel_a_dc_offset, 
                self._channel_a_bandwidth_limit
            )
            assert_pico_ok(self._status["ps6000aSetChannelOn"])
        else:
            self._status["ps6000aSetChannelOff"] = ps.ps6000aSetChannelOff(
                self._scope_handle, 
                PICO_CHANNEL.PICO_CHANNEL_A.value
            )
            assert_pico_ok(self._status["ps6000aSetChannelOff"])
        self._channel_a_active = active
        self.allocate_data_buffers()

    @property
    def channel_a_coupling(self):
        return self._channel_a_coupling

    @channel_a_coupling.setter
    def channel_a_coupling(self, coupling: enums.PICO_COUPLING):
        if self.channel_a_active:
            self.channel_a_active 			= False
            self._channel_a_coupling 		= coupling
            self.channel_a_active 			= True
        else:
            self._channel_a_coupling		= coupling

    @property
    def channel_a_range(self):
        return self._channel_a_range

    @channel_a_range.setter
    def channel_a_range(self, voltage_range: PICO_VOLTAGE):
        if self.channel_a_active:
            self.channel_a_active 			= False
            self._channel_a_range 			= voltage_range
            self.channel_a_active 			= True
        else:
            self._channel_a_range			= voltage_range

    @property
    def channel_a_dc_offset(self):
        return self._channel_a_dc_offset

    @channel_a_dc_offset.setter
    def channel_a_dc_offset(self, dc_offset: float):
        if self.channel_a_active:
            self.channel_a_active 			= False
            self._channel_a_dc_offset 		= dc_offset
            self.channel_a_active 			= True
        else:
            self._channel_a_dc_offset		= dc_offset

    @property
    def channel_a_bandwidth_limit(self):
        return self._channel_a_bandwidth_limit

    @channel_a_bandwidth_limit.setter
    def channel_a_bandwidth_limit(self, bandwidth_limit: enums.PICO_BANDWIDTH_LIMITER):
        if self.channel_a_active:
            self.channel_a_active 			= False
            self._channel_a_bandwidth_limit	= bandwidth_limit
            self.channel_a_active 			= True
        else:
            self._channel_a_bandwidth_limit	= bandwidth_limit

    @property
    def channel_b_active(self):
        return self._channel_b_active

    @channel_b_active.setter
    def channel_b_active(self, active: bool):
        if active:
            self._status["ps6000aSetChannelOn"] = ps.ps6000aSetChannelOn(
                self._scope_handle, 
                PICO_CHANNEL.PICO_CHANNEL_B.value,
                self._channel_b_coupling, 
                self._channel_b_range.value, 
                self._channel_b_dc_offset, 
                self._channel_b_bandwidth_limit
            )
            assert_pico_ok(self._status["ps6000aSetChannelOn"])
        else:
            self._status["ps6000aSetChannelOff"] = ps.ps6000aSetChannelOff(
                self._scope_handle, 
                PICO_CHANNEL.PICO_CHANNEL_B.value,
            )
            assert_pico_ok(self._status["ps6000aSetChannelOff"])
        self._channel_b_active = active
        self.allocate_data_buffers()

    @property
    def channel_b_coupling(self):
        return self._channel_b_coupling

    @channel_b_coupling.setter
    def channel_b_coupling(self, coupling: enums.PICO_COUPLING):
        if self.channel_b_active:
            self.channel_b_active 			= False
            self._channel_b_coupling 		= coupling
            self.channel_b_active 			= True
        else:
            self._channel_b_coupling		= coupling

    @property
    def channel_b_range(self):
        return self._channel_b_range

    @channel_b_range.setter
    def channel_b_range(self, voltage_range: PICO_VOLTAGE):
        if self.channel_b_active:
            self.channel_b_active 			= False
            self._channel_b_range 			= voltage_range
            self.channel_b_active 			= True
        else:
            self._channel_b_range			= voltage_range

    @property
    def channel_b_dc_offset(self):
        return self._channel_b_dc_offset

    @channel_b_dc_offset.setter
    def channel_b_dc_offset(self, dc_offset: float):
        if self.channel_b_active:
            self.channel_b_active 			= False
            self._channel_b_dc_offset 		= dc_offset
            self.channel_b_active 			= True
        else:
            self._channel_b_dc_offset		= dc_offset

    @property
    def channel_b_bandwidth_limit(self):
        return self._channel_b_bandwidth_limit

    @channel_b_bandwidth_limit.setter
    def channel_b_bandwidth_limit(self, bandwidth_limit: enums.PICO_BANDWIDTH_LIMITER):
        if self.channel_b_active:
            self.channel_b_active 			= False
            self._channel_b_bandwidth_limit	= bandwidth_limit
            self.channel_b_active 			= True
        else:
            self._channel_b_bandwidth_limit	= bandwidth_limit

    @property
    def channel_c_active(self):
        return self._channel_c_active

    @channel_c_active.setter
    def channel_c_active(self, active: bool):
        if active:
            self._status["ps6000aSetChannelOn"] = ps.ps6000aSetChannelOn(
                self._scope_handle, 
                PICO_CHANNEL.PICO_CHANNEL_C.value,
                self._channel_c_coupling, 
                self._channel_c_range.value, 
                self._channel_c_dc_offset, 
                self._channel_c_bandwidth_limit
            )
            assert_pico_ok(self._status["ps6000aSetChannelOn"])
        else:
            self._status["ps6000aSetChannelOff"] = ps.ps6000aSetChannelOff(
                self._scope_handle, 
                PICO_CHANNEL.PICO_CHANNEL_C.value,
            )
            assert_pico_ok(self._status["ps6000aSetChannelOff"])
        self._channel_c_active = active
        self.allocate_data_buffers()

    @property
    def channel_c_coupling(self):
        return self._channel_c_coupling

    @channel_c_coupling.setter
    def channel_c_coupling(self, coupling: enums.PICO_COUPLING):
        if self.channel_c_active:
            self.channel_c_active 			= False
            self._channel_c_coupling 		= coupling
            self.channel_c_active 			= True
        else:
            self._channel_c_coupling		= coupling

    @property
    def channel_c_range(self):
        return self._channel_c_range

    @channel_c_range.setter
    def channel_c_range(self, voltage_range: PICO_VOLTAGE):
        if self.channel_c_active:
            self.channel_c_active 			= False
            self._channel_c_range 			= voltage_range
            self.channel_c_active 			= True
        else:
            self._channel_c_range			= voltage_range

    @property
    def channel_c_dc_offset(self):
        return self._channel_c_dc_offset

    @channel_c_dc_offset.setter
    def channel_c_dc_offset(self, dc_offset: float):
        if self.channel_c_active:
            self.channel_c_active 			= False
            self._channel_c_dc_offset 		= dc_offset
            self.channel_c_active 			= True
        else:
            self._channel_c_dc_offset		= dc_offset

    @property
    def channel_c_bandwidth_limit(self):
        return self._channel_c_bandwidth_limit

    @channel_c_bandwidth_limit.setter
    def channel_c_bandwidth_limit(self, bandwidth_limit: enums.PICO_BANDWIDTH_LIMITER):
        if self.channel_c_active:
            self.channel_c_active 			= False
            self._channel_c_bandwidth_limit	= bandwidth_limit
            self.channel_c_active 			= True
        else:
            self._channel_c_bandwidth_limit	= bandwidth_limit

    @property
    def channel_d_active(self):
        return self._channel_d_active

    @channel_d_active.setter
    def channel_d_active(self, active: bool):
        if active:
            self._status["ps6000aSetChannelOn"] = ps.ps6000aSetChannelOn(
                self._scope_handle, 
                PICO_CHANNEL.PICO_CHANNEL_D.value,
                self._channel_d_coupling, 
                self._channel_d_range.value, 
                self._channel_d_dc_offset, 
                self._channel_d_bandwidth_limit
            )
            assert_pico_ok(self._status["ps6000aSetChannelOn"])
        else:
            self._status["ps6000aSetChannelOff"] = ps.ps6000aSetChannelOff(
                self._scope_handle, 
                PICO_CHANNEL.PICO_CHANNEL_D.value,
            )
            assert_pico_ok(self._status["ps6000aSetChannelOff"])
        self._channel_d_active = active
        self.allocate_data_buffers()

    @property
    def channel_d_coupling(self):
        return self._channel_d_coupling

    @channel_d_coupling.setter
    def channel_d_coupling(self, coupling: enums.PICO_COUPLING):
        if self.channel_d_active:
            self.channel_d_active 			= False
            self._channel_d_coupling 		= coupling
            self.channel_d_active 			= True
        else:
            self._channel_d_coupling		= coupling

    @property
    def channel_d_range(self):
        return self._channel_d_range

    @channel_d_range.setter
    def channel_d_range(self, voltage_range: PICO_VOLTAGE):
        if self.channel_d_active:
            self.channel_d_active 			= False
            self._channel_d_range 			= voltage_range
            self.channel_d_active 			= True
        else:
            self._channel_d_range			= voltage_range

    @property
    def channel_d_dc_offset(self):
        return self._channel_d_dc_offset

    @channel_d_dc_offset.setter
    def channel_d_dc_offset(self, dc_offset: float):
        if self.channel_d_active:
            self.channel_d_active 			= False
            self._channel_d_dc_offset 		= dc_offset
            self.channel_d_active 			= True
        else:
            self._channel_d_dc_offset		= dc_offset

    @property
    def channel_d_bandwidth_limit(self):
        return self._channel_d_bandwidth_limit

    @channel_d_bandwidth_limit.setter
    def channel_d_bandwidth_limit(self, bandwidth_limit: enums.PICO_BANDWIDTH_LIMITER):
        if self.channel_d_active:
            self.channel_d_active 			= False
            self._channel_d_bandwidth_limit	= bandwidth_limit
            self.channel_d_active 			= True
        else:
            self._channel_d_bandwidth_limit	= bandwidth_limit

    def get_number_of_active_channels(self) -> int:
        number_of_active_channels = 0
        if self.channel_a_active:
            number_of_active_channels = number_of_active_channels + 1
        if self.channel_b_active:
            number_of_active_channels = number_of_active_channels + 1
        if self.channel_c_active:
            number_of_active_channels = number_of_active_channels + 1
        if self.channel_d_active:
            number_of_active_channels = number_of_active_channels + 1
        return number_of_active_channels

    @property
    def trigger_active(self) -> bool:
        return self._trigger_active

    @trigger_active.setter
    def trigger_active(self, active: bool):
        self._status["ps6000aSetSimpleTrigger"] = ps.ps6000aSetSimpleTrigger(
            self._scope_handle,
            ctypes.c_int16(1) if active else ctypes.c_int16(0),
            self._trigger_channel, 
            self._trigger_threshold,
            self._trigger_direction,
            self._trigger_delay,
            self._trigger_auto_trigger_after_us
        )
        assert_pico_ok(self._status["ps6000aSetSimpleTrigger"])
        self._trigger_active = active

    @property
    def trigger_channel(self):
        return self._trigger_channel

    @trigger_channel.setter
    def trigger_channel(self, channel: enums.PICO_CHANNEL):
        if self.trigger_active:
            self.trigger_active 	= False
            self._trigger_channel 	= channel
            self.trigger_active 	= True
        else:
            self._trigger_channel	= channel

    @property
    def trigger_threshold(self):
        return self._trigger_threshold

    @trigger_threshold.setter
    def trigger_threshold(self, threshold: int):
        if self.trigger_active:
            self.trigger_active 	= False
            self._trigger_threshold = threshold
            self.trigger_active 	= True
        else:
            self._trigger_threshold = threshold

    @property
    def trigger_direction(self):
        return self._trigger_direction

    @trigger_direction.setter
    def trigger_direction(self, direction: enums.PICO_THRESHOLD_DIRECTION):
        if self.trigger_active:
            self.trigger_active 	= False
            self._trigger_direction = direction
            self.trigger_active 	= True
        else:
            self._trigger_direction = direction

    @property
    def trigger_delay(self):
        return self._trigger_delay

    @trigger_delay.setter
    def trigger_delay(self, delay: float):
        if self.trigger_active:
            self.trigger_active 	= False
            self._trigger_delay 	= delay
            self.trigger_active 	= True
        else:
            self._trigger_delay 	= delay

    @property
    def trigger_auto_trigger_after_us(self):
        return self._trigger_auto_trigger_after_us

    @trigger_auto_trigger_after_us.setter
    def trigger_auto_trigger_after_us(self, auto_trigger_after_us: float):
        if self.trigger_active:
            self.trigger_active 					= False
            self._trigger_auto_trigger_after_us 	= auto_trigger_after_us
            self.trigger_active 					= True
        else:
            self._trigger_auto_trigger_after_us 	= auto_trigger_after_us

    @property
    def timebase(self) -> int:
        return self._timebase

    @timebase.setter
    def timebase(self, tb: int):
        (fastest_timebase, fastest_time_interval) = self.compute_fastest_timebase()
        assert tb >= fastest_timebase, 'Timebase {} cannot be reached with current configuration! Minimal is {} {}.'.format(tb, fastest_timebase, fastest_time_interval)
        self._timebase = tb

    @property
    def sample_period(self) -> float:
        if self._timebase <= 4:
            return 2**self._timebase / 5_000_000_000
        else:
            return (self._timebase-4) / 156_250_000

    def compute_fastest_timebase(self):
        if self.get_number_of_active_channels() == 0:
            return

        enabled_channel_flags = 0
        if self.channel_a_active:
            enabled_channel_flags = enabled_channel_flags | enums.PICO_CHANNEL_FLAGS["PICO_CHANNEL_A_FLAGS"]
        if self.channel_b_active:
            enabled_channel_flags = enabled_channel_flags | enums.PICO_CHANNEL_FLAGS["PICO_CHANNEL_B_FLAGS"]
        if self.channel_c_active:
            enabled_channel_flags = enabled_channel_flags | enums.PICO_CHANNEL_FLAGS["PICO_CHANNEL_C_FLAGS"]
        if self.channel_d_active:
            enabled_channel_flags = enabled_channel_flags | enums.PICO_CHANNEL_FLAGS["PICO_CHANNEL_D_FLAGS"]
        timebase 		= ctypes.c_uint32(0)
        time_interval 	= ctypes.c_double(0.0)
        self._status["ps6000aGetMinimumTimebaseStateless"] = ps.ps6000aGetMinimumTimebaseStateless(self._scope_handle, enabled_channel_flags, ctypes.byref(timebase), ctypes.byref(time_interval), self._bit_resolution)
        assert_pico_ok(self._status["ps6000aGetMinimumTimebaseStateless"])
        return (timebase.value, time_interval.value)

    @property
    def number_of_captures(self):
        return self._number_of_captures

    @number_of_captures.setter
    def number_of_captures(self, number_of_captures: int):
        max_number_of_samples = ctypes.c_int64()
        self._status["ps6000aMemorySegments"] = ps.ps6000aMemorySegments(
            self._scope_handle, 
            number_of_captures, 
            ctypes.byref(max_number_of_samples)
        )
        assert_pico_ok(self._status["ps6000aMemorySegments"])
        
        self._number_of_captures = number_of_captures
        self._status["ps6000aSetNoOfCaptures"] = ps.ps6000aSetNoOfCaptures(
            self._scope_handle,
            self._number_of_captures
        )
        assert_pico_ok(self._status["ps6000aSetNoOfCaptures"])

    @property
    def number_of_samples(self):
        return self._number_of_samples

    @number_of_samples.setter
    def number_of_samples(self, number_of_samples: int):
        self._number_of_samples 	= number_of_samples
        self._update_buffer_size()

    @property
    def pre_trigger_percent(self):
        return self._pre_trigger_percent

    @pre_trigger_percent.setter
    def pre_trigger_percent(self, pre_trigger_percent: float):
        assert 0.0 <= pre_trigger_percent <= 1.0 
        self._pre_trigger_percent 	= pre_trigger_percent

    @property
    def pre_trigger_samples(self) -> int:
        if self.pre_trigger_percent == 0:
            return 0
        return int(self.number_of_samples * self.pre_trigger_percent)

    @property
    def post_trigger_samples(self) -> int:
        return self.number_of_samples - self.pre_trigger_samples

    def allocate_data_buffers(self):
        data_type				= enums.PICO_DATA_TYPE["PICO_INT16_T"]
        clear 					= enums.PICO_ACTION["PICO_CLEAR_ALL"]
        add 					= enums.PICO_ACTION["PICO_ADD"]

        self._data_a_buffers 	= []
        self._data_b_buffers 	= []
        self._data_c_buffers 	= []
        self._data_d_buffers 	= []
        self._trigger_info 		= (struct.PICO_TRIGGER_INFO * self._number_of_captures)()

        for capture in range(0, self.number_of_captures):
            if self._channel_a_active:
                channel_a_data_buffers = ( (ctypes.c_int16*self._buffer_size)(), (ctypes.c_int16*self._buffer_size)() )
                self._status["ps6000aSetDataBuffers"] = ps.ps6000aSetDataBuffers (
                    self._scope_handle,
                    PICO_CHANNEL.PICO_CHANNEL_A.value,
                    ctypes.byref(channel_a_data_buffers[0]),
                    ctypes.byref(channel_a_data_buffers[1]),
                    self.number_of_samples,
                    data_type,
                    capture,
                    self.downsample_mode,
                    add|clear if capture == 0 else add
                )
                assert_pico_ok(self._status["ps6000aSetDataBuffers"])
                self._data_a_buffers.append(channel_a_data_buffers)

            if self._channel_b_active:
                channel_b_data_buffers = ( (ctypes.c_int16*self._buffer_size)(), (ctypes.c_int16*self._buffer_size)() )
                self._status["ps6000aSetDataBuffers"] = ps.ps6000aSetDataBuffers(
                    self._scope_handle,
                    PICO_CHANNEL.PICO_CHANNEL_B.value,
                    ctypes.byref(channel_b_data_buffers[0]),
                    ctypes.byref(channel_b_data_buffers[1]),
                    self.number_of_samples,
                    data_type,
                    capture,
                    self.downsample_mode,
                    add
                )
                assert_pico_ok(self._status["ps6000aSetDataBuffers"])
                self._data_b_buffers.append(channel_b_data_buffers)

            if self._channel_c_active:
                channel_c_data_buffers = ( (ctypes.c_int16*self._buffer_size)(), (ctypes.c_int16*self._buffer_size)() )
                self._status["ps6000aSetDataBuffers"] = ps.ps6000aSetDataBuffers(
                    self._scope_handle,
                    PICO_CHANNEL.PICO_CHANNEL_C.value,
                    ctypes.byref(channel_c_data_buffers[0]),
                    ctypes.byref(channel_c_data_buffers[1]),
                    self._number_of_samples,
                    data_type,
                    capture,
                    self.downsample_mode,
                    add
                )
                assert_pico_ok(self._status["ps6000aSetDataBuffers"])
                self._data_c_buffers.append(channel_c_data_buffers)

            if self._channel_d_active:
                channel_d_data_buffers = ( (ctypes.c_int16*self._buffer_size)(), (ctypes.c_int16*self._buffer_size)() )
                self._status["ps6000aSetDataBuffers"] = ps.ps6000aSetDataBuffers(
                    self._scope_handle,
                    PICO_CHANNEL.PICO_CHANNEL_D.value,
                    ctypes.byref(channel_d_data_buffers[0]),
                    ctypes.byref(channel_d_data_buffers[1]),
                    self.number_of_samples,
                    data_type,
                    capture,
                    self.downsample_mode,
                    add
                )
                assert_pico_ok(self._status["ps6000aSetDataBuffers"])
                self._data_d_buffers.append(channel_d_data_buffers)

    def run_rapid_block_recording(self, capture_thread: CaptureThread):
        self._status["ps6000aRunBlock"] = ps.ps6000aRunBlock (
            self._scope_handle,
            self.pre_trigger_samples, 
            self.post_trigger_samples, 
            self.timebase,
            None, 
            0,
            None,
            None
        )
        assert_pico_ok(self._status["ps6000aRunBlock"])
        capture_thread.start()

    def wait_recording(self):
        ready 		= ctypes.c_int16(0)
        not_ready 	= ctypes.c_int16(0)
        while ready.value == not_ready.value:
            self._status['ps6000aIsReady'] = ps.ps6000aIsReady(self._scope_handle, ctypes.byref(ready))
            assert_pico_ok(self._status['ps6000aIsReady'])

    def get_values_bulk(self):
        overflows = (ctypes.c_int16*self._buffer_size)()
        self._status["ps6000aGetValuesBulk"] = ps.ps6000aGetValuesBulk(
            self._scope_handle,
            0,
            ctypes.byref(ctypes.c_int64(self._number_of_samples)),
            0, 
            self._number_of_captures-1,
            self._downsample_ratio,
            self._downsample_mode,
            ctypes.byref(overflows)
        )
        assert_pico_ok(self._status["ps6000aGetValuesBulk"])
        for overflow in overflows:
            if overflow != 0:
                self._overflow = True
 
    def get_values(self):
        overflow = ctypes.c_int16(0)
        self._status["ps6000aGetValues"] = ps.ps6000aGetValues(
            self._scope_handle,
            0,
            ctypes.byref(ctypes.c_int64(self.number_of_samples)),
            self.downsample_ratio,
            self.downsample_mode,
            0,
            ctypes.byref(overflow)
        )
        assert_pico_ok(self._status["ps6000aGetValues"])
        self._overflow = overflow.value != 0

    @property
    def overflow(self):
        return self._overflow
        
    def run_block_recording(self):
        self._status['ps6000aRunBlock'] = ps.ps6000aRunBlock(
            self._scope_handle,
            self.pre_trigger_samples, 
            self.post_trigger_samples, 
            self.timebase,
            None,
            0,
            None,
            None
        )
        assert_pico_ok(self._status["ps6000aRunBlock"])
    
    def download_trigger_info(self):
        self._status["ps6000aGetTriggerInfo"] 	= ps.ps6000aGetTriggerInfo (
            self._scope_handle,
            ctypes.byref(self._trigger_info),
            0,
            self._number_of_captures
        )
        assert_pico_ok(self._status['ps6000aGetTriggerInfo'])

    @property
    def trigger_info(self):
        return self._trigger_info

    @property
    def adc_limits(self) -> tuple[int, int]:
        min_adc_value = ctypes.c_int16()
        max_adc_value = ctypes.c_int16()
        self._status["ps6000aGetAdcLimits"] 	= ps.ps6000aGetAdcLimits (
            self._scope_handle,
            self._bit_resolution,
            ctypes.byref(min_adc_value),
            ctypes.byref(max_adc_value)
        )
        assert_pico_ok(self._status["ps6000aGetAdcLimits"])
        return min_adc_value.value, max_adc_value.value
    
    def convert_adc_to_millivolt(self, buffer, voltage_range: PICO_VOLTAGE):
        min_adc, max_adc    = self.adc_limits
        input_range         = None
        match voltage_range:
            case PICO_VOLTAGE.PICO_10MV:
                input_range = 10
            case PICO_VOLTAGE.PICO_20MV:
                input_range = 20
            case PICO_VOLTAGE.PICO_50MV:
                input_range	= 50
            case PICO_VOLTAGE.PICO_100MV:
                input_range	= 100
            case PICO_VOLTAGE.PICO_200MV:
                input_range = 200
            case PICO_VOLTAGE.PICO_500MV:
                input_range	= 500
            case PICO_VOLTAGE.PICO_1V:
                input_range = 1_000
            case PICO_VOLTAGE.PICO_2V:
                input_range = 2_000
            case PICO_VOLTAGE.PICO_5V:
                input_range = 5_000
            case PICO_VOLTAGE.PICO_10V:
                input_range = 10_000
            case PICO_VOLTAGE.PICO_20V:
                input_range	= 20_000
            case _:
                print("Something seems to be quite wrong my friend.")
        return np.array([(x * input_range) / max_adc for x in buffer])

    def convert_millivolt_to_adc(self, millivolt: float, voltage_range: PICO_VOLTAGE) -> int:
        min_adc, max_adc    = self.adc_limits
        # Use the official picosdk approach: range value is used as index
        channelInputRanges = [10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000, 50000, 100000, 200000]
        vRange = channelInputRanges[voltage_range.value]
        adcValue = round((millivolt * max_adc) / vRange)
        return adcValue

    def increment_voltage_range(self, channel: PICO_CHANNEL):
        match channel:
            case PICO_CHANNEL.PICO_CHANNEL_A:
                self.channel_a_active = False
                self._channel_a_range = PICO_VOLTAGE(self._channel_a_range.value + 1)
                self.channel_a_active = True
            case PICO_CHANNEL.PICO_CHANNEL_B:
                self._channel_b_range = PICO_VOLTAGE(self._channel_b_range.value + 1)
            case PICO_CHANNEL.PICO_CHANNEL_C:
                self._channel_c_range = PICO_VOLTAGE(self._channel_c_range.value + 1)
            case PICO_CHANNEL.PICO_CHANNEL_D:
                self._channel_d_range = PICO_VOLTAGE(self._channel_d_range.value + 1)
        time.sleep(1)
    
    def decrement_voltage_range(self, channel: enums.PICO_CHANNEL):
        match channel:
            case PICO_CHANNEL.PICO_CHANNEL_A:
                self._channel_a_range = PICO_VOLTAGE(self._channel_a_range.value - 1)
            case PICO_CHANNEL.PICO_CHANNEL_B:
                self._channel_b_range = PICO_VOLTAGE(self._channel_b_range.value - 1)
            case PICO_CHANNEL.PICO_CHANNEL_C:
                self._channel_c_range = PICO_VOLTAGE(self._channel_c_range.value - 1)
            case PICO_CHANNEL.PICO_CHANNEL_D:
                self._channel_d_range = PICO_VOLTAGE(self._channel_d_range.value - 1)
        time.sleep(1)

    """
    def ratio_to_lower_step(self, channel: enums.PICO_CHANNEL):
        voltage_range = None
        match channel:
            case enums.PICO_CHANNEL["PICO_CHANNEL_A"]:
                voltage_range = self._channel_a_range
            case enums.PICO_CHANNEL["PICO_CHANNEL_B"]:
                voltage_range = self._channel_b_range
            case enums.PICO_CHANNEL["PICO_CHANNEL_C"]:
                voltage_range = self._channel_c_range
            case enums.PICO_CHANNEL["PICO_CHANNEL_D"]:
                voltage_range = self._channel_d_range
        if voltage_range in [PICO_VOLTAGE.PICO_50MV, PICO_VOLTAGE.PICO_500MV, PICO_VOLTAGE.PICO_5V]:
            return 2.5
        else:
            return 2.0
    
    @property
    def downscaling_possible(self, channel: enums.PICO_CHANNEL):
        ratio_lower = self.ratio_to_lower_step(channel)
        data_max	= None
        data_min	= None
        match channel:
            case enums.PICO_CHANNEL["PICO_CHANNEL_A"]:
                data_max, data_min = self.channel_a_data(0)
            case enums.PICO_CHANNEL["PICO_CHANNEL_B"]:
                data_max, data_min = self.channel_b_data(0)
            case enums.PICO_CHANNEL["PICO_CHANNEL_C"]:
                data_max, data_min = self.channel_c_data(0)
            case enums.PICO_CHANNEL["PICO_CHANNEL_D"]:
                data_max, data_min = self.channel_d_data(0)
        #return data_max * ratio_lower < max_voltage and data_min * ratio_lower < max_voltage 
    """

    @property
    def time_axis(self):
        return np.linspace(0, (self.number_of_samples-1) * self.sample_period, self.number_of_samples // self.downsample_ratio)

    def channel_a_data(self, capture_no: int):
        min_buffer = self.convert_adc_to_millivolt(buffer=self._data_a_buffers[capture_no][0], voltage_range=self._channel_a_range)
        max_buffer = self.convert_adc_to_millivolt(buffer=self._data_a_buffers[capture_no][1], voltage_range=self._channel_a_range)
        return min_buffer, max_buffer

    def channel_a_data_raw(self, capture_no: int):
        min_buffer = np.array(self._data_a_buffers[capture_no][0], dtype=np.int16)
        max_buffer = np.array(self._data_a_buffers[capture_no][1], dtype=np.int16)
        return min_buffer, max_buffer

    def channel_b_data(self, capture_no: int):
        min_buffer = self.convert_adc_to_millivolt(buffer=self._data_b_buffers[capture_no][0], voltage_range=self._channel_b_range)
        max_buffer = self.convert_adc_to_millivolt(buffer=self._data_b_buffers[capture_no][1], voltage_range=self._channel_b_range)
        return min_buffer, max_buffer

    def channel_b_data_raw(self, capture_no: int):
        min_buffer = np.array(self._data_b_buffers[capture_no][0], dtype=np.int16)
        max_buffer = np.array(self._data_b_buffers[capture_no][1], dtype=np.int16)
        return min_buffer, max_buffer

    def channel_c_data(self, capture_no: int):
        min_buffer = self.convert_adc_to_millivolt(buffer=self._data_c_buffers[capture_no][0], voltage_range=self._channel_c_range)
        max_buffer = self.convert_adc_to_millivolt(buffer=self._data_c_buffers[capture_no][1], voltage_range=self._channel_c_range)
        return min_buffer, max_buffer

    def channel_c_data_raw(self, capture_no: int):
        min_buffer = np.array(self._data_c_buffers[capture_no][0], dtype=np.int16)
        max_buffer = np.array(self._data_c_buffers[capture_no][1], dtype=np.int16)
        return min_buffer, max_buffer

    def channel_d_data(self, capture_no: int):
        min_buffer = self.convert_adc_to_millivolt(buffer=self._data_d_buffers[capture_no][0], voltage_range=self._channel_d_range)
        max_buffer = self.convert_adc_to_millivolt(buffer=self._data_d_buffers[capture_no][1], voltage_range=self._channel_d_range)
        return min_buffer, max_buffer

    def channel_d_data_raw(self, capture_no: int):
        min_buffer = np.array(self._data_d_buffers[capture_no][0], dtype=np.int16)
        max_buffer = np.array(self._data_d_buffers[capture_no][1], dtype=np.int16)
        return min_buffer, max_buffer
    
    @property
    def signal_generator_frequency(self) -> float:
        return self.__signal_generator_frequency
    
    @signal_generator_frequency.setter
    def signal_generator_frequency(self, freq: float):
        self._status["ps6000aSigGenFrequency"] = ps.ps6000aSigGenFrequency(
            self._scope_handle,
            freq
        )
        assert_pico_ok(self._status["ps6000aSigGenFrequency"])
        self.__signal_generator_frequency = freq
    
    @property
    def signal_generator_dc_offset(self) -> float:
        return self.__signal_generator_dc_offset
    
    @signal_generator_dc_offset.setter
    def signal_generator_dc_offset(self, dc_offset: float):
        self._status["ps6000aSigGenRange"] = ps.ps6000aSigGenRange(
            self._scope_handle,
            self.signal_generator_vpp,
            dc_offset
        )
        assert_pico_ok(self._status["ps6000aSigGenRange"])
        self.__signal_generator_dc_offset = dc_offset

    @property
    def signal_generator_vpp(self) -> float:
        return self.__signal_generator_vpp
    
    @signal_generator_vpp.setter
    def signal_generator_vpp(self, vpp: float):
        self._status["ps6000aSigGenRange"] = ps.ps6000aSigGenRange(
            self._scope_handle,
            vpp,
            self.__signal_generator_dc_offset
        )
        assert_pico_ok(self._status["ps6000aSigGenRange"])
        self.__signal_generator_vpp = vpp

    @property
    def signal_generator_filter(self) -> bool:
        return self.__signal_generator_filter
    
    @signal_generator_filter.setter
    def signal_generator_filter(self, filter: bool):
        self._status["ps6000aSigGenFilter"] = ps.ps6000aSigGenFilter(
            self._scope_handle,
            enums.PICO_SIGGEN_FILTER_STATE['PICO_SIGGEN_FILTER_ON'] if filter else enums.PICO_SIGGEN_FILTER_STATE['PICO_SIGGEN_FILTER_OFF']
        )
        assert_pico_ok(self._status["ps6000aSigGenFilter"])
        self.__signal_generator_filter = filter

    @property
    def signal_generator_on(self) -> bool:
        return self.__signal_generator_on
    
    @signal_generator_on.setter
    def signal_generator_on(self, on: bool):
        enabled 								= ctypes.c_int16(1) if on else ctypes.c_int16(0)
        sweep_enabled 							= ctypes.c_int16(0)
        trigger_enabled 						= ctypes.c_int16(0)
        automatic_clock_optimisation_enabled 	= ctypes.c_int16(1)
        override_automatic_clock_and_prescale	= ctypes.c_int16(0)
        frequency 								= ctypes.c_double(0.0)
        stop_frequency							= ctypes.c_double(0.0)
        frequency_increment						= ctypes.c_double(0.0)
        dwell_time								= ctypes.c_double(0.0)

        self._status["ps6000aSigGenApply"] = ps.ps6000aSigGenApply(
            self._scope_handle,
            enabled,
            sweep_enabled,
            trigger_enabled,
            automatic_clock_optimisation_enabled,
            override_automatic_clock_and_prescale,
            ctypes.byref(frequency),
            ctypes.byref(stop_frequency),
            ctypes.byref(frequency_increment),
            ctypes.byref(dwell_time)
        )

        assert_pico_ok(self._status["ps6000aSigGenApply"])
        self.__signal_generator_frequency 	= frequency.value
        self.__signal_generator_on 			= on
    
    @property
    def signal_generator_waveform(self):
        return self.__signal_generator_waveform
    
    @signal_generator_waveform.setter
    def signal_generator_waveform(self, waveform: enums.PICO_WAVE_TYPE):
        self._status["ps6000aSigGenWaveform"] = ps.ps6000aSigGenWaveform(
            self._scope_handle,
            waveform,
            None,
            0
        )
        assert_pico_ok(self._status["ps6000aSigGenWaveform"])
        self.__signal_generator_waveform = waveform
    
    @property
    def signal_generator_duty_cycle(self) -> float:
        return self.__signal_generator_duty_cycle
    
    @signal_generator_duty_cycle.setter
    def signal_generator_duty_cycle(self, duty_cycle: float):
        assert 0 <= duty_cycle <= 100.0
        self._status["ps6000aSigGenWaveformDutyCycle"] = ps.ps6000aSigGenWaveformDutyCycle(
            self._scope_handle,
            duty_cycle
        )
        assert_pico_ok(self._status["ps6000aSigGenWaveformDutyCycle"])
        self.__signal_generator_duty_cycle = duty_cycle

    # =========================================================================
    # STREAMING MODE
    # =========================================================================

    def _streaming_thread_func(self):
        """Background thread that polls for streaming data and calls callback."""
        data_type   = enums.PICO_DATA_TYPE["PICO_INT16_T"]
        add         = enums.PICO_ACTION["PICO_ADD"]
        while self._streaming_running:
            streaming_data_info = struct.PICO_STREAMING_DATA_INFO(PICO_CHANNEL.PICO_CHANNEL_A.value, self._downsample_mode, data_type, 0, 0, 0, 0)
            trigger_info        = struct.PICO_STREAMING_DATA_TRIGGER_INFO(0, 0, 0)

            status = ps.ps6000aGetStreamingLatestValues (
                self._scope_handle,
                ctypes.byref(streaming_data_info),
                1,
                ctypes.byref(trigger_info)
            )

            if streaming_data_info.noOfSamples > 0:
                n       = streaming_data_info.noOfSamples
                start   = streaming_data_info.startIndex
                buf_idx = self._streaming_buffer_index
                samples = np.array(self._streaming_buffers_a[buf_idx][start:start+n], dtype=np.int16)
                self._streaming_callback(samples)

            # Buffer full - switch to next
            if status != PICO_STATUS["PICO_OK"]:
                self._streaming_buffer_index = (self._streaming_buffer_index + 1) % self._streaming_buffer_count
                if self._channel_a_active:
                    ps.ps6000aSetDataBuffer(
                        self._scope_handle,
                        PICO_CHANNEL.PICO_CHANNEL_A.value,
                        ctypes.byref(self._streaming_buffers_a[self._streaming_buffer_index]),
                        self._streaming_buffer_size,
                        data_type,
                        0,
                        self._downsample_mode,
                        add
                    )

    def allocate_streaming_buffers(self, buffer_size: int, buffer_count: int = 10):
        """Allocate buffers for streaming mode.

        Args:
            buffer_size: Number of samples per SDK buffer
            buffer_count: Number of SDK buffers to rotate through
        """
        self._streaming_buffer_size = buffer_size
        self._streaming_buffer_count = buffer_count
        self._streaming_buffer_index = 0
        self._streaming_running = False
        self._streaming_thread = None

        data_type = enums.PICO_DATA_TYPE["PICO_INT16_T"]
        clear = enums.PICO_ACTION["PICO_CLEAR_ALL"]
        add = enums.PICO_ACTION["PICO_ADD"]

        action = clear | add

        if self._channel_a_active:
            self._streaming_buffers_a = ((ctypes.c_int16 * buffer_size) * buffer_count)()
            self._status["ps6000aSetDataBuffer"] = ps.ps6000aSetDataBuffer(
                self._scope_handle,
                PICO_CHANNEL.PICO_CHANNEL_A.value,
                ctypes.byref(self._streaming_buffers_a[0]),
                buffer_size,
                data_type,
                0,  # waveform index
                self._downsample_mode,
                action
            )
            assert_pico_ok(self._status["ps6000aSetDataBuffer"])
            action = add

        if self._channel_b_active:
            self._streaming_buffers_b = ((ctypes.c_int16 * buffer_size) * buffer_count)()
            self._status["ps6000aSetDataBuffer"] = ps.ps6000aSetDataBuffer(
                self._scope_handle,
                PICO_CHANNEL.PICO_CHANNEL_B.value,
                ctypes.byref(self._streaming_buffers_b[0]),
                buffer_size,
                data_type,
                0,
                self._downsample_mode,
                action
            )
            assert_pico_ok(self._status["ps6000aSetDataBuffer"])

        if self._channel_c_active:
            self._streaming_buffers_c = ((ctypes.c_int16 * buffer_size) * buffer_count)()
            self._status["ps6000aSetDataBuffer"] = ps.ps6000aSetDataBuffer(
                self._scope_handle,
                PICO_CHANNEL.PICO_CHANNEL_C.value,
                ctypes.byref(self._streaming_buffers_c[0]),
                buffer_size,
                data_type,
                0,
                self._downsample_mode,
                action
            )
            assert_pico_ok(self._status["ps6000aSetDataBuffer"])

        if self._channel_d_active:
            self._streaming_buffers_d = ((ctypes.c_int16 * buffer_size) * buffer_count)()
            self._status["ps6000aSetDataBuffer"] = ps.ps6000aSetDataBuffer(
                self._scope_handle,
                PICO_CHANNEL.PICO_CHANNEL_D.value,
                ctypes.byref(self._streaming_buffers_d[0]),
                buffer_size,
                data_type,
                0,
                self._downsample_mode,
                action
            )
            assert_pico_ok(self._status["ps6000aSetDataBuffer"])

    def run_streaming(self, callback):
        """Start continuous streaming acquisition with callback.

        Args:
            callback: Function called with new samples: callback(samples: np.ndarray)
            sample_interval_ns: Output sample interval in nanoseconds (after downsampling).
                               Raw rate = sample_interval_ns / downsample_ratio.
                               E.g., 40ns with 200x downsample = 0.2ns raw = 5GS/s.

        Note on achieving 5 GS/s in streaming mode:
            The SDK quantizes the sample interval to achievable values. To get true 5 GS/s
            (200ps raw), the output interval must be an exact multiple of 200ps * downsample_ratio.

            5 GS/s configurations (10-bit, 1 channel) - all achieve 5.00 GS/s raw:
              - downsample   8: output  1.6ns -> 625.0 MS/s effective (highest rate, least averaging)
              - downsample  16: output  3.2ns -> 312.5 MS/s effective
              - downsample  32: output  6.4ns -> 156.2 MS/s effective (good balance)
              - downsample  64: output 12.8ns ->  78.1 MS/s effective
              - downsample 128: output 25.6ns ->  39.1 MS/s effective
              - downsample 256: output 51.2ns ->  19.5 MS/s effective (most averaging)

            Non-optimal configurations (raw rate < 5 GS/s):
              - downsample  50: requested 10ns -> actual 12.8ns, raw=256ps = 3.91 GS/s
              - downsample 100: requested 20ns -> actual 25.6ns, raw=256ps = 3.91 GS/s
              - downsample 200: requested 40ns -> actual 44.8ns, raw=224ps = 4.46 GS/s

            Formula: For 5 GS/s, use sample_interval_ns = 0.2 * downsample_ratio
            (where downsample_ratio is a power of 2: 8, 16, 32, 64, 128, 256, ...)
        """
        self._streaming_callback = callback
        # 0.2ns (200ps) raw = 5 GS/s, output interval = 0.2 * downsample_ratio
        sample_interval = ctypes.c_double(0.2 * self._downsample_ratio)

        # maxPostTriggerSamples is RAW samples, not output samples
        # buffer_size is output samples, so multiply by downsample_ratio
        max_raw_samples = self._streaming_buffer_size * self._downsample_ratio

        self._status["ps6000aRunStreaming"] = ps.ps6000aRunStreaming(
            self._scope_handle,
            ctypes.byref(sample_interval),
            enums.PICO_TIME_UNITS["PICO_NS"],
            0,  # maxPreTriggerSamples
            max_raw_samples,  # maxPostTriggerSamples (raw samples)
            0,  # autoStop = False (continuous)
            self._downsample_ratio,
            self._downsample_mode
        )
        assert_pico_ok(self._status["ps6000aRunStreaming"])
        self._streaming_sample_interval_ns = sample_interval.value
        self._streaming_buffer_index = 0

        # Start background polling thread
        self._streaming_running = True
        self._streaming_thread = threading.Thread(target=self._streaming_thread_func, daemon=True)
        self._streaming_thread.start()

    def stop_streaming(self):
        """Stop streaming acquisition."""
        self._streaming_running = False
        if self._streaming_thread:
            self._streaming_thread.join(timeout=1.0)
        self._status["ps6000aStop"] = ps.ps6000aStop(self._scope_handle)
        assert_pico_ok(self._status["ps6000aStop"])

    def close(self):
        self._status["ps6000aCloseUnit"] = ps.ps6000aCloseUnit(self._scope_handle)
        assert_pico_ok(self._status["ps6000aCloseUnit"])