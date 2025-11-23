# PicoScope 6426A Python API

Python API for controlling PicoScope 6426A oscilloscope.

## Installation

```bash
pip install -e .
```

Or with optional dependencies:

```bash
pip install -e ".[examples]"
```

## Requirements

- Python >= 3.10
- numpy
- picosdk

## Usage

```python
from ps6426a import PicoScope6426A, PICO_VOLTAGE, PICO_CHANNEL
from picosdk.PicoDeviceEnums import picoEnum as enums

with PicoScope6426A() as scope:
    # Configure resolution
    scope.bit_resolution = enums.PICO_DEVICE_RESOLUTION['PICO_DR_12BIT']
    
    # Configure channel
    scope.channel_a_range = PICO_VOLTAGE.PICO_1V
    scope.channel_a_active = True
    
    # Configure trigger
    scope.trigger_active = True
    
    # Set sampling parameters
    scope.timebase = 5
    scope.number_of_samples = 10000
    scope.number_of_captures = 1
    
    # Allocate buffers and capture
    scope.allocate_data_buffers()
    scope.run_block_recording()
    scope.wait_recording()
    scope.get_values()
    
    # Get data
    min_data, max_data = scope.channel_a_data(0)
```

## Features

- Support for all 4 channels (A, B, C, D)
- Multiple bit resolutions (8, 10, 12 bit)
- Configurable voltage ranges from 10mV to 20V
- AC/DC coupling
- Bandwidth limiting
- Advanced triggering
- Rapid block capture mode
- Signal generator support
- Downsampling modes
- Automatic overflow detection

## License

MIT