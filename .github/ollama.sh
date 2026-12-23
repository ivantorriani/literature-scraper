#!/bin/sh
# Install Ollama, which runs the models. The download sometimes fails, so try three times.
for try in 1 2 3; do
  curl -fsSL https://ollama.com/install.sh | sh && exit 0
  sleep 10
done
exit 1
