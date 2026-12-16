# colab

Google Colab GPU compute — allocate runtimes (subject to availability), execute Python, run durable processes, transfer files.

Use for GPU-heavy work the local machine cannot do: Blender/Cycles rendering, ML training, large batch compute. Rules: colab_start picks the GPU tier; render/execute in small resumable pieces; checkpoint outputs off the runtime continuously because preemption loses everything; ALWAYS colab_stop when done — idle runtimes burn the user's compute-unit balance. Check what is running with colab_sessions.
