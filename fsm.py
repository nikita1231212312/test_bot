from aiogram.fsm.state import StatesGroup, State

class SubmissionFSM(StatesGroup):
    # Добавляем состояния
    WaitingForRejectionReason = State()  # Это новое состояние
    WaitingForEditMessage = State()  # Уже существующее состояние
