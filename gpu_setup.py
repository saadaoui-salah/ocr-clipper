#!/usr/bin/env python3
"""
GPU Setup and Diagnostics for RTX 5080

Helps configure and verify GPU acceleration for your system.
"""

import logging
import sys

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


def check_torch_cuda():
    """Check PyTorch CUDA availability and device info."""
    logger.info("=" * 80)
    logger.info("PyTorch CUDA Configuration")
    logger.info("=" * 80)
    
    try:
        import torch
        logger.info(f"PyTorch version: {torch.__version__}")
        
        cuda_available = torch.cuda.is_available()
        logger.info(f"CUDA available: {cuda_available}")
        
        if cuda_available:
            logger.info(f"CUDA version: {torch.version.cuda}")
            logger.info(f"cuDNN version: {torch.backends.cudnn.version()}")
            logger.info(f"GPU devices: {torch.cuda.device_count()}")
            
            for i in range(torch.cuda.device_count()):
                props = torch.cuda.get_device_properties(i)
                logger.info(f"  Device {i}: {props.name}")
                logger.info(f"    Capability: {props.major}.{props.minor}")
                logger.info(f"    Total Memory: {props.total_memory / 1e9:.2f} GB")
                logger.info(f"    Max Threads per Block: {props.maxThreadsPerBlock}")
            
            # Test CUDA operations
            logger.info("\nTesting CUDA operations...")
            try:
                test_tensor = torch.randn(100, 100).cuda()
                logger.info("✓ CUDA tensor creation successful")
                
                result = torch.matmul(test_tensor, test_tensor)
                logger.info("✓ CUDA matrix multiplication successful")
                del test_tensor, result
            except Exception as e:
                logger.error(f"✗ CUDA operation failed: {e}")
        else:
            logger.warning("✗ CUDA not available!")
            logger.info("  Install CUDA support: pip install torch torchvision --index-url https://download.pytorch.org/whl/cu118")
        
        return cuda_available
    
    except ImportError:
        logger.error("✗ PyTorch not installed")
        logger.info("  Install: pip install torch")
        return False
    except Exception as e:
        logger.error(f"✗ Error checking CUDA: {e}")
        return False


def check_easyocr():
    """Check EasyOCR GPU support."""
    logger.info("\n" + "=" * 80)
    logger.info("EasyOCR Configuration")
    logger.info("=" * 80)
    
    try:
        import easyocr
        logger.info(f"EasyOCR version: {easyocr.__version__}")
        
        # Try initializing with GPU
        logger.info("Initializing EasyOCR Reader with GPU...")
        reader = easyocr.Reader(['en'], gpu=True, verbose=False)
        logger.info("✓ EasyOCR GPU initialization successful")
        
        # Test OCR
        import numpy as np
        test_image = np.random.randint(0, 256, (100, 200, 3), dtype=np.uint8)
        result = reader.readtext(test_image)
        logger.info(f"✓ EasyOCR inference successful ({len(result)} regions detected)")
        
        return True
    
    except ImportError:
        logger.error("✗ EasyOCR not installed")
        logger.info("  Install: pip install easyocr")
        return False
    except Exception as e:
        logger.error(f"✗ EasyOCR GPU failed: {e}")
        logger.info("Attempting CPU fallback...")
        
        try:
            reader = easyocr.Reader(['en'], gpu=False, verbose=False)
            logger.info("✓ EasyOCR CPU initialization successful")
            return False
        except Exception as e2:
            logger.error(f"✗ EasyOCR CPU also failed: {e2}")
            return False


def check_pyav():
    """Check PyAV video decoding support."""
    logger.info("\n" + "=" * 80)
    logger.info("PyAV Video Processing")
    logger.info("=" * 80)
    
    try:
        import av
        logger.info(f"PyAV version: {av.__version__}")
        logger.info(f"libav version: {av.library.version()}")
        
        # Check for CUDA support in ffmpeg
        import subprocess
        try:
            result = subprocess.run(['ffmpeg', '-codecs'], capture_output=True, text=True, timeout=5)
            if 'h264' in result.stdout and 'cuda' in result.stdout.lower():
                logger.info("✓ FFmpeg CUDA codec support detected")
                return True
            else:
                logger.warning("⚠ FFmpeg CUDA support not detected (CPU decoding will be used)")
                logger.info("  To enable: Rebuild FFmpeg with CUDA support")
                return False
        except:
            logger.warning("⚠ Could not check FFmpeg codecs")
            return False
    
    except ImportError:
        logger.error("✗ PyAV not installed")
        logger.info("  Install: pip install PyAV")
        return False
    except Exception as e:
        logger.error(f"✗ Error checking PyAV: {e}")
        return False


def check_environment():
    """Check system environment variables."""
    logger.info("\n" + "=" * 80)
    logger.info("Environment Configuration")
    logger.info("=" * 80)
    
    import os
    
    env_vars = {
        'CUDA_PATH': 'CUDA installation directory',
        'CUDA_HOME': 'CUDA home directory',
        'PATH': 'System PATH',
        'LD_LIBRARY_PATH': 'Library path (Linux)',
        'CUDA_LAUNCH_BLOCKING': 'CUDA launch blocking (debug)',
        'CUDA_VISIBLE_DEVICES': 'Visible CUDA devices',
    }
    
    for var, description in env_vars.items():
        value = os.environ.get(var, 'Not set')
        if var == 'PATH' and len(value) > 100:
            value = value[:100] + "..."
        logger.info(f"{var}: {value} ({description})")


def main():
    """Run all GPU diagnostics."""
    logger.info("GPU Acceleration Diagnostic Report")
    logger.info("=" * 80)
    logger.info(f"System: {sys.platform}")
    logger.info(f"Python: {sys.version.split()[0]}")
    
    results = {}
    
    # Run checks
    results['CUDA'] = check_torch_cuda()
    results['EasyOCR'] = check_easyocr()
    results['PyAV'] = check_pyav()
    check_environment()
    
    # Summary
    logger.info("\n" + "=" * 80)
    logger.info("GPU Diagnostic Summary")
    logger.info("=" * 80)
    
    for component, available in results.items():
        status = "✓ Ready" if available else "✗ Not Available"
        logger.info(f"{component}: {status}")
    
    if all(results.values()):
        logger.info("\n✓ GPU acceleration fully configured!")
        return 0
    else:
        logger.warning("\n⚠ Some components need configuration")
        logger.info("\nTo fix:")
        if not results['CUDA']:
            logger.info("1. Install CUDA Toolkit 11.8+ from https://developer.nvidia.com/cuda-downloads")
            logger.info("2. Reinstall PyTorch: pip install --upgrade torch torchvision --index-url https://download.pytorch.org/whl/cu118")
        if not results['EasyOCR']:
            logger.info("3. Reinstall EasyOCR: pip install --upgrade easyocr")
        logger.info("\nAfter installation, reboot and run this script again.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
