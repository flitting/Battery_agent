def get_key(path= "openai_key.key"):
    with open(path) as f:
        line = f.readline()
    if line is not None:
        return line