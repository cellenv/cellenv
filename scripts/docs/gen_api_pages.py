"""Write the API reference pages at build time, so a new public module cannot be left undocumented.

mkdocs-gen-files runs this inside the build: the pages below exist only in the built site.
"""
import mkdocs_gen_files

PAGES = {
    "cellenv-envelope": ("cellenv-envelope", "The safety layer, and the only package a reviewer has to read.",
                         ["cellenv_envelope.policy", "cellenv_envelope.guard", "cellenv_envelope.decision",
                          "cellenv_envelope.audit", "cellenv_envelope.report", "cellenv_envelope.store"]),
    "cellenv": ("cellenv", "Templates, the simulator, the local runner and the client.",
                ["cellenv.template", "cellenv.runner", "cellenv.device", "cellenv.templates",
                 "cellenv.scaffold", "cellenv.client", "cellenv.backends"]),
    "cellenv-protocol": ("cellenv-protocol", "The messages a lab server and a device agent exchange.",
                         ["cellenv_protocol.messages", "cellenv_protocol.limits"]),
}

for slug, (title, blurb, modules) in PAGES.items():
    with mkdocs_gen_files.open(f"api/{slug}.md", "w") as f:
        print(f"# {title}\n\n{blurb}\n", file=f)
        for module in modules:
            print(f"::: {module}\n", file=f)
