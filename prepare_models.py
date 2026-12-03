from faster_whisper import WhisperModel
import openwakeword.utils

print('Preparing local speech model...')
WhisperModel('base',device='cpu',compute_type='int8',cpu_threads=4)
print('Preparing Hey Jarvis model...')
openwakeword.utils.download_models(['hey_jarvis'])
print('Speech models ready. Run setup_model.bat if Qwen is not yet installed.')
