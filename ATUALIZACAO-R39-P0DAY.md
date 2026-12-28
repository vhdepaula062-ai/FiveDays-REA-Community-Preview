# Atualiza??o R39 P0Day

- Corre??o: bot?es minimizar / maximizar-restaurar / fechar da janela (UI frameless R35) voltaram a responder.
  - Causa: a UI chamava `pywebview.api.window_control(minimize|maximize|close)`, mas o bridge expunha s? `window_minimize/toggle_maximize/close`.
  - Fix: `brand_runner.bind_window()` agora exp?e `window_control(action)` (mapeado para os handlers nativos) junto das fun??es j? existentes.
- Vers?o empacotada: `FiveDays REA - R39 P0Day.exe` (Windows x64, PyInstaller).
- Agentes: OpenCode Infinite (texto, local, sem ferramentas). Motor pentest R37 inclu?do (alvos autorizados).
