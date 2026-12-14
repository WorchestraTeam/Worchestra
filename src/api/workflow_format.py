import json


def normalize_workflow_document(document: dict) -> dict:
    """Project the engine's named YAML mappings into the HTTP schema."""
    jobs = document.get("jobs")
    if not isinstance(jobs, dict):
        return document

    normalized = []
    for job_id, definition in jobs.items():
        if not isinstance(definition, dict):
            raise ValueError(f"jobs.{job_id}: ожидается объект")
        job = {**definition, "id": job_id}
        if "src" in job:
            job.setdefault("scriptName", job.pop("src"))
        if "virtualenv" in job:
            job.setdefault("environmentRef", job.pop("virtualenv"))
        if "timeout" in job:
            timeout = job.pop("timeout")
            if timeout != 0:
                job.setdefault("timeoutSeconds", timeout)
        for field in ("inputs", "outputs"):
            if isinstance(job.get(field), dict):
                job[field] = _normalize_ports(job[field], f"jobs.{job_id}.{field}", field == "inputs")
        normalized.append(job)
    return {**document, "jobs": normalized}


def _normalize_ports(ports: dict, path: str, inputs: bool) -> list[dict]:
    normalized = []
    for name, spec in ports.items():
        if not isinstance(spec, dict):
            raise ValueError(f"{path}.{name}: ожидается объект")
        port = {**spec, "name": name}
        if inputs and "sourceKind" not in port:
            if "job.output" in port:
                reference = port.pop("job.output")
                if isinstance(reference, str):
                    reference = reference.replace(".", "/", 1)
                port.update(sourceKind="jobOutput", sourceRef=reference)
            elif "var_name" in port:
                port.update(sourceKind="variable", sourceRef=port.pop("var_name"))
            elif "const" in port:
                port.update(sourceKind="literal", sourceValue=json.dumps(port.pop("const"), ensure_ascii=False))
            elif "path" in port:
                port.update(sourceKind="externalFile", sourceRef=port.pop("path"))
        normalized.append(port)
    return normalized
