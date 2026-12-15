from pathlib import Path
import subprocess, hashlib, datetime, json, sys, concurrent.futures

pages = """first-steps path-params query-params body query-params-str-validations path-params-numeric-validations query-param-models body-multiple-params body-fields body-nested-models schema-extra-example extra-data-types cookie-params header-params cookie-param-models header-param-models response-model extra-models response-status-code request-forms request-form-models request-files request-forms-and-files handling-errors path-operation-configuration encoder body-updates dependencies dependencies/classes-as-dependencies dependencies/sub-dependencies dependencies/dependencies-in-path-operation-decorators dependencies/global-dependencies dependencies/dependencies-with-yield security security/first-steps security/get-current-user security/simple-oauth2 middleware cors bigger-applications background-tasks metadata static-files testing debugging @additional-status-codes @custom-response @response-headers @response-cookies @response-change-status-code @using-request-directly @websockets @events @testing-dependencies @async-tests @sub-applications @templates @behind-a-proxy @path-operation-advanced""".split()


def fetch(page):
    url = (
        "https://fastapi.tiangolo.com/zh/"
        + ("advanced/" if page.startswith("@") else "tutorial/")
        + page.strip("@")
        + "/"
    )
    doc = page.replace("/", "_").replace("@", "advanced_")
    meta = Path("raw", doc + ".json")
    if meta.exists() and "--refresh" not in sys.argv:
        return
    tmp = meta.with_suffix(".temp")
    try:
        final = subprocess.check_output(
            [
                "curl.exe",
                "-fsSL",
                "--retry",
                "2",
                "--max-time",
                "40",
                "-w",
                "%{url_effective}",
                url,
                "-o",
                str(tmp),
            ]
        ).decode()
        data = tmp.read_bytes()
        assert b"<article" in data and "/zh/" in final
        sha = hashlib.sha256(data).hexdigest()
        tmp.replace(Path("raw", sha + ".html"))
        meta.write_text(
            json.dumps(
                dict(
                    doc_id=doc,
                    url=final,
                    sha256=sha,
                    date=datetime.datetime.now().astimezone().isoformat(),
                )
            )
        )
    except Exception as exc:
        print(page, exc)


if __name__ == "__main__":
    Path("raw").mkdir(exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        list(pool.map(fetch, pages))
