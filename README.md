# UNO Q FM Radio
Local Windows browser frontend for FM-SDR-Tuner with RTL-TCP (Arduino UNO Q). Python 3, no dependencies. Audio is played by the tuner, not streamed by the web UI.

## Run
Start FM-SDR-Tuner with its existing configuration and `--auto-start`; REST on localhost:9090 and XDR on localhost:7373 (empty password). Run `python radio.py` and open http://127.0.0.1:9092/. Stop scanning before shutting down the application. No changes to the tuner binaries are required.

## Development
`python -m unittest discover -s tests -v`. The simulated tuner covers scan completion, cancellation, mute confirmation, error recovery, duplicate start and manual tuning. Hardware testing is still needed. Browser memories are kept in localStorage. RDS retains the v0.3 decoder, with reset/suspension during tuning and scanning; full RDS validation and character mapping are future work.

During scanning, frequency control belongs to the Python server; audio is muted and prior frequency and volume restored after completion or cancellation. The current network request must finish or time out before cancellation cleanup. If the tuner is disconnected or forcibly terminated, restoration cannot be guaranteed. Do not use competing tuner clients simultaneously.
