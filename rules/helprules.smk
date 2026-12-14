# Help rules: the DAG and general wildcard rules for compiling documents
# paths, files and config come from the Snakefile, which includes this file


rule make_dag:
    input:
        snakefile = "Snakefile",
        dgp_rules = files.dgp_smk,
        analysis_rules = files.analysis_smk,
        helprules = files.helprules_smk,
        config_file = files.config,
        # Project setup module (since it defines file paths and structure)
        project_setup = "project_setup.py"
    output:
        dag = "dag.pdf",
    shell:
        """
        snakemake --forceall --dag --config sub={config[sub]} use_stata={config[use_stata]} | dot -Tpdf > {output.dag}
        """


# Ensure folder contains either 'analysis' or 'dgp' as a path segment (works on Windows and *nix)
# and that filename doesn't contain / or \ (path separators)
DOC_CONSTRAINTS = {
    "folder": ".*(?:^|[\\/])(analysis|dgp)(?:[\\/]|$).*",
    "filename": r"[^/\x5c]+",   # \x5c is a backslash (snakemake warns about a literal double backslash)
}


rule compile_tex:
    '''
    Compiles {folder}/{filename}.tex to PDF. So requesting a .pdf file (for example in the all rule)
    makes snakemake look for a .tex file with the same name and compile it, using everything
    in the output folder next to it as input
    '''
    wildcard_constraints:
        **DOC_CONSTRAINTS
    input:
        # Everything in the output directory of the folder
        project_setup.get_all_files_in_output,
        tex_file = "{folder}/{filename}.tex"
    output:
        pdf_file = "{folder}/{filename}.pdf"
    shell:
        """
        cd {wildcards.folder} && pdflatex -interaction=nonstopmode -halt-on-error {wildcards.filename}.tex
        """


rule compile_md:
    '''
    Same as compile_tex, but for markdown files (using pandoc)
    '''
    wildcard_constraints:
        **DOC_CONSTRAINTS
    input:
        project_setup.get_all_files_in_output,
        md_file = "{folder}/{filename}.md"
    output:
        pdf_file = "{folder}/{filename}.pdf"
    shell:
        """
        cd {wildcards.folder} && pandoc {wildcards.filename}.md -o {wildcards.filename}.pdf
        """
