# English CSV model

Use PowerShell from ai_training. The isolated Windows Python 3.12 environment uses numpy 2.5.5, gguf 0.19.0 and llama-cpp-python 0.3.19. The newer 0.3.38 CPU wheel failed with an illegal instruction on the inspected machine.

## Install the trained adapter without retraining

Use the project setup for the web server first. The following commands use the original local Ollama base and the bundled ticketbot-lora.npz weights. The merged 2.8 GB file is rebuilt locally. The CSV files are only needed for retraining or evaluation.

    ollama pull llama3.2:3b
    uv venv --python 3.12 .ticketenv
    uv pip install --python .ticketenv/Scripts/python.exe numpy==2.5.5 gguf==0.19.0
    ./.ticketenv/Scripts/python.exe fit_head.py --bundled
    ollama create ticketbot-english:csv1 -f TicketBot.Modelfile

Use the base blob identified below if the upstream Ollama tag changes. For retraining install llama-cpp-python==0.3.19 from the CPU wheel index https://abetlen.github.io/llama-cpp-python/whl/cpu in the same environment. The --bundled option always selects the shipped adapter. Local training writes a separate adapter under ticketfit.

## Run and roll back

Stop any existing server on the selected port before starting another. From ai_training run

    .\.ticketenv\Scripts\python.exe serve_ticketbot.py
    # For the original weights after stopping the candidate
    .\.ticketenv\Scripts\python.exe serve_ticketbot.py --original

The launcher selects OLLAMA_MODEL for this server process. Normal app startup prefers ticketbot-english:csv1 and falls back to local llama3.2:3b when the trained tag is absent. Remove an older OLLAMA_MODEL override from your environment or .env to enable automatic selection. The dedicated launcher checks for the requested tag before starting. The original Ollama tag remains unchanged. Both use the same application-side input checks, English guidance, scoped tools, signed previews and confirmation checks. No model is authorized to run actions. The user issue field supplies earlier troubleshooting context. The app does not forward ticket records or entire chat histories to Ollama.

## Reproduce the local training run

These commands use the installed original Llama 3.2 3B GGUF blob with prefix dde5aa3fc5ff. They require several GB free. Keep ticketfit local. It contains the source conversations, cached features, output weights and raw evaluation replies. The train and test filenames are read from the current Windows user's Downloads directory. Use a new tag before importing another build.

    .\.ticketenv\Scripts\python.exe ticketfit.py
    .\.ticketenv\Scripts\python.exe fit_head.py
    ollama create ticketbot-english:csv1 -f TicketBot.Modelfile
    .\.ticketenv\Scripts\python.exe compare_ticketbot.py llama3.2:3b
    .\.ticketenv\Scripts\python.exe compare_ticketbot.py ticketbot-english:csv1
    $env:OLLAMA_MODEL = 'ticketbot-english:csv1'
    ..\ticket-management-system\.venv\Scripts\python.exe -m pytest ticket_smoke.py -s -p no:cacheprovider

The loader checks English labels, alternating messages against individual CSV columns, sensitive patterns and normalized first messages. Holdout prompts take precedence. Each assistant token including the end marker is predicted from the preceding causal state. Hidden states from the unchanged quantized model are cached by token sequence. The low-rank adapter uses two FP32 matrices with rank 8 on the output projection only. Only vocabulary rows present as training targets are trainable. The optimizer uses full-vocabulary softmax with the frozen part cached, Adam and five fixed epochs. No held-out gradients or early stopping. The exporter preserves the original quantized input embeddings and writes a separate merged FP16 output projection in a new GGUF. It never edits the Ollama blob.

metrics.json gives mean teacher-forced negative log likelihood and top-1 token accuracy, before FP16 rounding. The two eval JSON files compare actual Ollama generations on identical raw Llama prompts and reference history, with greedy decoding capped at 55 tokens. Word F1 measures lexical overlap. It cannot establish factuality or semantic correctness. Truncation may affect the comparison. The test set is small, and raw predictions bypass application protections. Review replies before using the candidate beyond local testing.
