import ctypes
import time

# Windows flags
ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001

def keep_awake():
    ctypes.windll.kernel32.SetThreadExecutionState(
        ES_CONTINUOUS | ES_SYSTEM_REQUIRED
    )

def release():
    ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)

if __name__ == "__main__":
    print("Keeping system awake... Press Ctrl+C to stop.")

    try:
        while True:
            keep_awake()
            time.sleep(30)  # refresh every 30 sec
    except KeyboardInterrupt:
        release()
        print("Sleep allowed again.")