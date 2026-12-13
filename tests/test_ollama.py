import threading
import time

from app.readers.ollama import ModelMemory


def test_model_is_released_between_batches_and_never_while_reading():
    memory, active, unloads, unsafe = ModelMemory(), [], [], []

    def unload():
        unloads.append(1)
        if active:
            unsafe.append(1)

    def read():
        for _ in range(4):
            with memory.use(unload):
                active.append(1)
                time.sleep(0.002)
                active.pop()

    workers = [threading.Thread(target=read) for _ in range(3)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(timeout=5)
    assert len(unloads) == 3 and not unsafe  # 12 reads in batches of 3
