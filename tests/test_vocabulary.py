from localtranscriptor import vocabulary as V


def test_parse_and_prompt():
    text = "# comment\nOpenVINO: Intel toolkit\n- EBComm\nNPU = accelerator\nopenvino\nKubernetes - orchestration\n"
    assert V.parse(text) == [("OpenVINO", "Intel toolkit"), ("EBComm", ""), ("NPU", "accelerator"),
                             ("Kubernetes", "orchestration")]
    assert V.whisper_prompt(text, "es") == "En esta conversación se habló de OpenVINO, EBComm, NPU y Kubernetes."
    assert V.whisper_prompt("", "es") == ""
    assert V.whisper_usage(text) == (4, 4)


def test_prompt_is_capped():
    text = "\n".join(f"term{i:03d}" for i in range(200))
    used, total = V.whisper_usage(text)
    assert total == 200 and 0 < used < 200
    assert len(V.whisper_prompt(text)) < V.WHISPER_MAX_CHARS + 80


def test_echo():
    p = V.whisper_prompt("OpenVINO\nEBComm\nNPU", "en")
    assert V.is_prompt_echo(p, p)
    assert V.is_prompt_echo("we talked about OpenVINO, EBComm and NPU", p)
    assert not V.is_prompt_echo("we deployed OpenVINO on the NPU yesterday", p)


def test_llm_block_in_prompt():
    from localtranscriptor.llm import prompts as P

    t = P.load_prompt(P.BUILTIN, "en", "OpenVINO: Intel toolkit").format(transcript="[00:00:00] [You] hi")
    assert "- OpenVINO: Intel toolkit" in t and t.index("OpenVINO") < t.index("[You] hi")


def test_extra_instructions_go_before_the_transcript():
    from localtranscriptor.llm.prompts import load_prompt

    p = load_prompt("meeting", "es", "Kubernetes", "Reunión de ventas; enfócate en precios {sin llaves}")
    text = p.format(transcript="TEXTO")
    assert text.index("Kubernetes") < text.index("enfócate en precios {sin llaves}") < text.index("TEXTO")
    assert "INDICACIONES ADICIONALES" in text
    assert "INDICACIONES" not in load_prompt("meeting", "es", "", "  ").format(transcript="x")
