"""The command lovable-git-bridge. Claude uses it through the skills of the plugin, and it works by hand as well."""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import VERSION, BridgeError, Undecided, git, host
from .files import differences
from .flow import Bridge
from .projects import DEFAULTS, GROUPS, NEVER, Project, Projects, check, home
from .state import OPEN, REF
from .text import quoted, short, some

ROOT = Path(__file__).resolve().parents[2]


def next_step(me, delivery, request=None):
    """What to do now. `request` is what the host says about the request at this moment."""
    state, folder = delivery["state"], me.project.work / "production"
    if state == "merged" or request and request["state"] == "merged":
        return "finish"
    if state == "open":
        news = me.shared("production") != me.state.base()
        approval = "" if delivery["approval"] else " --approval “the developer's words”, only after they reviewed exactly this draft"
        return f"{'import (brings production into Lovable), then ' if news else ''}accepting{approval}; then accept the draft in Lovable, once; then accepted"
    if state == "submitted":
        if request and request["state"] == "closed":
            return "close rejected “reason”; or submit, to open a new request"
        if request and request["clean"] and not request["auto"] and not request["waiting"]:
            return "submit --merge now, if the developer wants it merged; then finish"
        return "finish, as soon as it is merged"
    return {
        "accepting": "find out in Lovable whether the draft was accepted, then accepted. Never accept twice",
        "accepted": "branch",
        "resolving": f"settle the files in {folder}, then branch --continue",
        "on_branch": f"read the diff in {folder} and commit it, then check",
        "checked": "submit",
    }[state]


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="surrogateescape")  # names of files can hold any bytes
    options = parser().parse_args(argv)
    try:
        options.run(options)
        return 0
    except Undecided as question:
        print(question)
        return 1
    except BridgeError as problem:
        print(f"Error: {problem}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


def parser():
    top = argparse.ArgumentParser(prog="lovable-git-bridge", description="Delivers reviewed Lovable drafts to a production repository, and brings production back into Lovable.", epilog="Exit codes: 0 done, 1 something has to be decided or done first, 2 stopped by an error.")
    top.add_argument("--version", action="version", version=VERSION)
    commands = top.add_subparsers(dest="command", required=True, metavar="COMMAND")

    def command(name, run, text, project=True, network=True):
        one = commands.add_parser(name, help=text, description=text)
        one.set_defaults(run=run)
        if project:
            one.add_argument("--project", default="", help="name of the project; without it, the repository you are in decides")
        if network:
            one.add_argument("--offline", action="store_true", help="go on with what is known here when a remote does not answer; nothing is pushed")
        return one

    command("doctor", doctor, "check the tools and all connected projects", project=False, network=False)
    projects = commands.add_parser("project", help="connect, show and change projects").add_subparsers(dest="action", required=True, metavar="ACTION")
    one = projects.add_parser("add", help="connect a Lovable clone with a production clone")
    one.add_argument("name")
    one.add_argument("--lovable", default="", help="folder of the clone of the repository that Lovable is connected to")
    one.add_argument("--production", default="", help="folder of the clone of the production repository")
    one.add_argument("--profile", default="", help="JSON file with settings for this project")
    one.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="a setting, for example production.branch=develop")
    one.set_defaults(run=project_add)
    projects.add_parser("list", help="all connected projects").set_defaults(run=project_list)
    one = projects.add_parser("show", help="the settings of a project")
    one.add_argument("name", nargs="?", default="")
    one.set_defaults(run=project_show)
    one = projects.add_parser("set", help="change one setting")
    one.add_argument("name")
    one.add_argument("key", help="for example production.merge, never or checks.production")
    one.add_argument("value", help="text, or JSON for a list")
    one.set_defaults(run=project_set)
    one = projects.add_parser("rename", help="give a project another name on this machine; open work moves along")
    one.add_argument("name")
    one.add_argument("new", metavar="NEW")
    one.set_defaults(run=project_rename)
    one = projects.add_parser("remove", help="forget a project; its repositories and its delivery record stay")
    one.add_argument("name")
    one.set_defaults(run=project_remove)

    command("compare", compare, "show how both repositories differ, and who has the newer version")
    one = command("adopt", adopt, "record the common starting point of both repositories; changes no branch")
    one.add_argument("--newer", nargs=2, action="append", default=[], metavar=("SIDE", "FILE"), help="decide a file: production or lovable has the newer version (can be repeated)")
    one.add_argument("--again", action="store_true", help="replace the starting point that is recorded")
    one = command("status", status, "where every delivery stands, and what comes next")
    one.add_argument("--all", action="store_true", help="all connected projects")
    one.add_argument("--json", action="store_true")
    one = command("import", import_, "bring the newest production into Lovable main")
    one.add_argument("--continue", dest="go_on", action="store_true", help="after everything in conflict is settled")
    one.add_argument("--abort", action="store_true", help="give the import up; nothing was pushed")
    one.add_argument("--again", nargs="+", default=[], metavar="FILE", help="bring production's version of these files in once more, after somebody restored an older one in Lovable")
    one.add_argument("--without", nargs="+", default=[], metavar="FILE", help="with --continue: what production changed in these files is left out on purpose")
    one.add_argument("--no-checks", action="store_true")
    one = command("start", start, "begin the delivery of one draft")
    one.add_argument("name", help="name of the draft or feature")
    one.add_argument("--draft", default="", help="id of the draft in Lovable")
    one.add_argument("--issue", default="")
    one.add_argument("--approval", default="", help="the words with which the developer approved acceptance")
    one.add_argument("--everything", action="store_true", help="no draft: deliver all work on Lovable main that production does not have")
    one.add_argument("--again", default="", metavar="ID", help="deliver a rejected feature once more; corrections are added with `more`")
    one.add_argument("--meant", nargs="+", default=[], metavar="FILE", help="with --everything: these files went back to an older version on purpose")
    one = command("accepting", accepting, "fix the starting point, right before the draft is accepted")
    one.add_argument("--approval", default="", help="the words with which the developer approved acceptance, if `start` does not have them")
    one.add_argument("--issue", default="")
    one = command("accepted", accepted, "record which commits on Lovable main are the feature")
    one.add_argument("--to", default="", metavar="COMMIT", help="all commits up to this one")
    one.add_argument("--only", nargs="+", default=[], metavar="COMMIT", help="exactly these commits")
    one.add_argument("--since", default="", metavar="COMMIT", help="last commit before the feature, when acceptance did not begin here")
    one.add_argument("--wait", type=int, default=0, metavar="SECONDS", help="wait for Lovable's push")
    one.add_argument("--by", choices=("mcp", "developer"), default="mcp", help="who confirmed that the draft is accepted")
    one = command("branch", branch, "make the production branch with the feature on it")
    one.add_argument("name", nargs="?", default="")
    one.add_argument("--continue", dest="go_on", action="store_true", help="after everything in conflict is settled")
    one.add_argument("--existing", action="store_true", help="the branch was made by hand already; take it over")
    one = command("more", more, "add a later correction from Lovable to the branch")
    one.add_argument("--to", default="", metavar="COMMIT", help="all commits after the feature, up to this one")
    one.add_argument("--only", nargs="+", default=[], metavar="COMMIT", help="exactly these commits")
    one.add_argument("--since", default="", metavar="COMMIT", help="last commit before the correction")
    one.add_argument("--wait", type=int, default=0, metavar="SECONDS", help="wait for Lovable's push")
    command("check", check_, "examine the branch and run the checks of the project")
    one = command("submit", submit, "push the branch and open the request")
    one.add_argument("--title", default="")
    one.add_argument("--body-file", default="", metavar="FILE", help="description of the request, - for standard input")
    one.add_argument("--draft", action="store_true", help="open it as a draft request")
    one.add_argument("--merge", choices=("none", "when-ready", "now"), default="none", help="only when the developer asked for it")
    one.add_argument("--url", default="", help="address of a request that was opened by hand")
    one = command("review", review, "ask how the request stands")
    one.add_argument("--merged", action="store_true", help="the developer says that it is merged; git confirms it")
    one = command("finish", finish, "after the merge: bring what was accepted back to Lovable")
    one.add_argument("--no-checks", action="store_true")
    one = command("close", close, "end a delivery that is not merged")
    one.add_argument("how", choices=("rejected", "abandoned", "unaccepted"), help="rejected: production does not want the feature. abandoned: this delivery is given up. unaccepted: Lovable says that the draft was not accepted")
    one.add_argument("reason")
    one.add_argument("--request", action="store_true", help="close the open request on the host too, only when the developer wants that")
    one = command("take-back", take_back, "remove a rejected feature from Lovable main")
    one.add_argument("id")
    one = command("record", record, "after two machines changed the delivery record: keep the one of this machine, or the shared one", network=False)
    one.add_argument("which", choices=("mine", "theirs"))
    one = command("engine", engine, "the history-based copy scripts, for cases without a known starting point", network=False)
    one.add_argument("direction", choices=("from", "to"))
    one.add_argument("rest", nargs=argparse.REMAINDER, help="options of the engine; --help lists them")
    return top


def bridge(options):
    return Bridge(Projects().get(options.project), online=not getattr(options, "offline", False))


# --- tools and projects


def doctor(options):
    good = True

    def line(ok, text, hint=""):
        nonlocal good
        good = good and ok is not False
        print(f"  {'ok     ' if ok else 'missing' if ok is False else 'note   '} {text}{'' if ok else ' – ' + hint}")

    print(f"lovable-git-bridge {VERSION}, projects in {home() / 'projects.json'}")
    found = git.version()
    line(found >= (2, 38), f"git {found[0]}.{found[1]}", "2.38 or newer is needed")
    line(sys.version_info >= (3, 9), f"python {sys.version_info[0]}.{sys.version_info[1]}", "3.9 or newer is needed")
    for tool, why in (("gh", "pull requests on GitHub"), ("glab", "merge requests on GitLab")):
        line(True if shutil.which(tool) else None, f"{tool} for {why}", "without it, requests are opened by hand")
    bash = subprocess.run(["bash", "-c", "echo $((BASH_VERSINFO[0]*100+BASH_VERSINFO[1]))"], capture_output=True, text=True).stdout.strip() if shutil.which("bash") else "0"
    line(True if int(bash or 0) >= 404 and shutil.which("rsync") else None, "bash 4.4 and rsync for the engine", "only needed for `lovable-git-bridge engine`")
    projects = Projects()
    for name in projects.all:
        try:
            project = Project(name, projects.all[name])
            check(project)
            there = host.of(project)
            line(True, f"project {name}: {project.lovable.path} → {project.production.path}{f' ({there.server})' if there else ''}")
            if not there:
                line(None, f"project {name}", "requests are opened by hand, because its host is not GitHub or GitLab, or the tool for it is missing")
            elif not there.signed_in():
                line(None, f"project {name}", f"{there.server} does not know you or does not answer; sign in with: {there.tool} auth login --hostname {there.server}")
        except BridgeError as problem:
            line(False, f"project {name}", str(problem))
    if not projects.all:
        print("  no project is connected yet")
    if not good:
        raise Undecided("Something is missing, see above.")


def _value(text):
    try:
        return json.loads(text)
    except ValueError:
        return text


def _put(settings, key, value):
    parts = key.split(".")
    known = DEFAULTS
    for part in parts[:-1]:
        known = known.get(part) if isinstance(known, dict) else None
        settings = settings.setdefault(part, {})
    if not isinstance(known, dict) or parts[-1] not in known:
        raise BridgeError(f"unknown setting: {key}")
    settings[parts[-1]] = str(value) if isinstance(known[parts[-1]], str) else value
    if parts[-1] == "path":
        settings["path"] = str(Path(settings["path"]).expanduser().resolve())


def _over(under, given):
    """Settings that were given, and for all others those from the record."""
    return {**under, **{key: {**under.get(key, {}), **value} if key in GROUPS else value for key, value in given.items()}}


def _read(name):
    try:
        return Path(name).expanduser().read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as problem:
        raise BridgeError(f"{name} cannot be read: {problem}") from problem


def project_add(options):
    projects = Projects()
    try:
        settings = json.loads(_read(options.profile)) if options.profile else {}
    except ValueError as broken:
        raise BridgeError(f"{options.profile} is not valid JSON: {broken}") from broken
    if options.name in projects.all:
        raise BridgeError(f"{options.name} is already connected; change it with: project set, or remove it first")
    for side in ("lovable", "production"):
        if getattr(options, side):
            settings.setdefault(side, {})["path"] = getattr(options, side)
        if settings.get(side, {}).get("path"):
            settings[side]["path"] = str(Path(settings[side]["path"]).expanduser().resolve())
    for pair in options.set:
        key, _, value = pair.partition("=")
        _put(settings, key, _value(value))
    data = Bridge(projects.checked(options.name, settings)).state.refresh().data
    if data.get("settings"):
        settings = _over({key: value for key, value in data["settings"].items() if key in DEFAULTS}, settings)
    project = projects.put(options.name, settings)  # only now, so that a failure leaves nothing behind
    print(f"{options.name} is connected: {project.lovable.path} → {project.production.path}\nSaved in {projects.file}.")
    if data.get("settings"):
        print("It was connected before. Its rules and checks are taken from its record; what you gave now goes first.")
    there = host.of(project)
    print(f"Requests: {there.word}s on {there.server}." if there else "Requests are opened by hand: the host is not GitHub or GitLab, or the tool for it is missing (gh, glab).")
    print(f"Next: lovable-git-bridge {'status' if data['base'] else 'compare'} --project {options.name}")


def project_list(options):
    projects = Projects()
    for name, settings in projects.all.items():
        project = Project(name, settings)
        print(f"{name}\n  Lovable     {project.lovable.path} ({project['lovable']['branch']})\n  production  {project.production.path} ({project['production']['branch']})")
    if not projects.all:
        print("No project is connected yet.")


def project_show(options):
    project = Projects().get(options.name)
    print(json.dumps({project.name: project.settings}, indent=2, ensure_ascii=False))
    print("\nNever carried, besides the rules under “never”:\n  " + "  ".join(line for line in NEVER.split("\n") if line and not line.startswith("#")))


def project_set(options):
    projects = Projects()
    settings = json.loads(json.dumps(projects.get(options.name).settings))
    _put(settings, options.key, _value(options.value))
    me = Bridge(projects.put(options.name, settings))
    with me.state.only_me():
        if me.state.refresh().data["base"]:
            me.state.data["settings"] = me.project.common()
            me.state.save(f"Setting {options.key}")
    print(f"{options.name}: {options.key} = {options.value}")
    remote = me.project["lovable"]["remote"]
    if options.key == "share" and not me.project["share"] and me.project.lovable.try_line("ls-remote", remote, REF):
        print(f"What was shared so far is still on the remote. To remove it, in {me.project.lovable.path}: git push {remote} :{REF}")


def project_rename(options):
    projects = Projects()
    project = projects.get(options.name)
    if project.lovable.path.is_dir() and project.production.path.is_dir():
        with Bridge(project).state.only_me():
            projects.rename(project, options.new)
    else:
        projects.rename(project, options.new)
    print(f"{options.name} is now called {options.new}. Its settings, its record and all open work are as they were.")


def project_remove(options):
    projects = Projects()
    project = projects.get(options.name)
    if project.lovable.path.is_dir():  # otherwise the clone is gone, and there is nothing to ask
        me = Bridge(project)
        active = me.state.read().active()
        if active:
            raise BridgeError(f"“{active['name']}” is still in progress ({active['state']}); finish or close it first")
        if me.state.data.get("import"):
            raise BridgeError("an import is not finished; finish it, or: import --abort")
    shutil.rmtree(project.work)
    del projects.all[options.name]
    projects.save()
    print(f"{options.name} is forgotten. Its repositories and its delivery record in {project.lovable.path} are as they were.")


# --- setup


def compare(options):
    me = bridge(options)
    production, lovable = me.look()
    groups = {}
    for path, (verdict, _) in me.compare().items():
        groups.setdefault(verdict, []).append(path)
    print(f"{me.project.name}: production {short(production)}, Lovable {short(lovable)}, {len(groups.pop('same', []))} files are the same")
    for verdict in sorted(groups):
        print(f"\n{verdict} ({len(groups[verdict])}):\n{some(groups[verdict], 30)}")
    for side, git_ in (("lovable", me.project.lovable), ("production", me.project.production)):
        own = sorted(me.files.stays(git_.entries(me.tip(side))))
        print(f"\nstays in {side} ({len(own)}): {', '.join(sorted({path.split('/')[0] for path in own})) or 'nothing'}")
    if any(verdict.startswith("unclear") for verdict in groups):
        raise Undecided("\nFor the unclear files somebody has to say who has the newer version, then: adopt --newer production FILE --newer lovable FILE …")
    print("\nNext: adopt" if me.state.data["base"] is None else "")


def adopt(options):
    me = bridge(options)
    me.look()
    if me.state.data["base"] is not None and (me.state.active() or me.state.data.get("import")):
        raise BridgeError("a delivery or an import is in progress; the starting point must not change now")
    if me.state.data["base"] is not None and not options.again:
        raise BridgeError("a starting point is recorded already, and every import and delivery keeps it right. Only if it is really wrong: adopt --again")
    for side, _ in options.newer:
        if side not in ("production", "lovable"):
            raise BridgeError("--newer is followed by production or lovable, and a file")
    with me.state.only_me():
        verdicts = me.adopt({path: side for side, path in options.newer})
    count = {}
    for path, (verdict, _) in verdicts.items():
        count[verdict] = count.get(verdict, 0) + 1
    print(f"The common starting point of {me.project.name} is recorded. No branch was changed.")
    if sum(number for verdict, number in count.items() if verdict in ("production is newer", "only in production", "both changed it")):
        print("Production has news for Lovable: the first delivery brings them in, or run: import")
    waiting = me.undelivered()
    if waiting:
        print(f"{len(waiting)} file(s) on Lovable main are not in production. A draft is delivered without them; to deliver them, use: start NAME --everything")


# --- the flow


def status(options):
    projects = Projects()
    names = list(projects.all) if options.all else [projects.get(options.project).name]
    if not names:
        print("No project is connected yet. Start with: lovable-git-bridge project add")
    everything, silent = {}, []
    for name in names:
        me = Bridge(projects.get(name), online=not options.offline, say=(lambda *_: None) if options.json else print)
        try:
            everything[name] = one_status(me, options)
        except BridgeError as problem:
            if not options.all:
                raise
            silent.append(name)
            everything[name] = {"error": str(problem)}
            me.say(f"{name}: {problem}")
    if options.json:
        print(json.dumps(everything, indent=2, ensure_ascii=False))
    if silent:
        raise BridgeError(f"no answer about: {', '.join(silent)}")


def one_status(me, options):
    production, lovable = me.look()
    data, active = me.state.data, me.state.active()
    facts = {"production": production, "lovable": lovable, "import": data.get("import"), "active": active}
    say = me.say
    say(f"{me.project.name}: Lovable {short(lovable)}, production {short(production)}")
    if me.project["lovable"]["project_id"] or me.project["lovable"]["url"]:
        say("  In Lovable: " + " ".join(filter(None, (me.project["lovable"]["project_id"], me.project["lovable"]["url"]))))
    else:
        say(f"  The project in Lovable is not recorded; when you know its id: project set {me.project.name} lovable.project_id ID")
    if data["base"] is None:
        say("  No common starting point is recorded yet. Next: compare, then adopt")
        return facts
    if me.stranger():
        say(f"  Attention: {me.stranger()} does not contain the commit where both sides were in step the last time. Another repository or branch, or its history was rewritten")
    if me.apart():
        say(f"  Attention: {me.apart()}")
    undone = me.undone()
    if undone:
        say(f"  Attention: these files on Lovable main went back to what they were before an import, so what production changed is missing there:\n{some(undone)}\n  To bring it in once more: import --again {quoted(undone)}")
    base, here, there = me.state.base(), me.shared("lovable"), me.shared("production")
    news = [path for paths in differences(base, there) for path in paths if here.get(path) != there.get(path)]
    facts["production_news"] = news
    say(f"  Production has {len(news)} changed file(s) that Lovable does not have yet." if news else "  Lovable has everything from production.")
    if data.get("import"):
        say(f"  An import of production {short(data['import']['production'])} waits in {me.project.work / 'lovable'}. Next: settle it, then import --continue")
    if active:
        request = me.ask_host(active)
        review_ = facts["request"] = request or active.get("review") or {}
        say(f"  In progress: “{active['name']}” ({active['state']}){' for ' + active['issue'] if active['issue'] else ''}, last step {active['steps'][-1]['when']}: {active['steps'][-1]['what']}")
        if review_.get("url"):
            say(f"    {review_['url']}: {review_['state']}{', it merges by itself when ready' if review_.get('auto') and review_['state'] == 'open' else ''}{'; ' + '; '.join(review_['waiting']) if review_.get('waiting') else ''}{'' if request else ' (as it was known last)'}")
        unsent = me.unsent(active) if active.get("sent") else []
        if unsent:
            say(f"    {len(unsent)} commit(s) on {active['branch']} are not sent yet, in {me.project.work / 'production'}. They need: check, submit")
        for entry in me.corrections(active):
            say(f"    Newer on Lovable main, in files of this feature: {me.line(entry)}. If it is a correction: more --only {short(entry[0])}")
        say(f"    Next: {next_step(me, active, request)}")
    else:
        say("  No delivery is in progress.")
    waiting = set(me.undelivered())
    covered = {}
    for delivery in data["deliveries"]:
        if delivery["ranges"] and not delivery.get("base_moved") and not delivery.get("removed") and not delivery.get("again"):
            mine = waiting & set(me.feature(delivery)[0])
            if mine and delivery is not active:
                covered[f"{delivery['name']} ({delivery['state']}, {delivery['id']})"] = sorted(mine)
            waiting -= mine
    facts["undelivered"] = {**covered, "no delivery": sorted(waiting)}
    if not covered and not waiting:
        say("  Lovable main has nothing that production does not have." if not active or active.get("base_moved") or not active["ranges"] else "  Besides this delivery, Lovable main has nothing that production does not have.")
    else:
        say("  On Lovable main and not in production:")
        for name, paths in covered.items():
            say(f"    {name}: {len(paths)} file(s)")
        if waiting:
            say(f"    in no delivery: {len(waiting)} file(s)\n" + some(sorted(waiting), 8).replace("  ", "      ", 1).replace("\n  ", "\n      "))
            commits = me.unexplained()
            facts["commits"] = commits
            for commit, who, day, subject, _ in commits[-8:]:
                say(f"      {short(commit)}  {day}  {who}: {subject}")
    done = [delivery for delivery in data["deliveries"] if delivery["state"] not in OPEN]
    if done:
        say("  Earlier: " + "; ".join(f"{delivery['name']} ({delivery['state']})" for delivery in done[-5:]))
    facts["deliveries"] = data["deliveries"]
    return facts


def import_(options):
    me = bridge(options)
    with me.state.only_me():
        if options.abort:
            me.abort_import()
        else:
            me.bring_in(options.go_on, checks=not options.no_checks, again=options.again, without=options.without)


def start(options):
    me = bridge(options)
    with me.state.only_me():
        delivery = me.start(options.name, options.draft, options.issue, options.approval, options.everything, options.again, options.meant)
    print(f"Started “{delivery['name']}” ({delivery['id']}). Next: {next_step(me, delivery)}")
    if options.everything or options.again:
        _feature(me, delivery)


def accepting(options):
    me = bridge(options)
    with me.state.only_me():
        delivery = me.accepting(options.approval, options.issue)
    print(f"Starting point: Lovable main {short(delivery['lovable_before'])}, production {short(delivery['production_before'])}.\nNow accept exactly this draft, once: “{delivery['name']}”{' (' + delivery['draft'] + ')' if delivery['draft'] else ''}. Then: accepted --wait 120")


def _feature(me, delivery):
    travels, stays = me.feature(delivery)
    print(f"The feature changes {len(travels)} file(s) that go to production:\n{some(travels, 40)}")
    if stays:
        print(f"These changes stay in Lovable:\n{some(stays)}")
    notes = [(pattern, note) for pattern, note in me.project["notes"].items() if me.files.matching(pattern + "\n", travels)]
    for pattern, note in notes:
        print(f"Keep in mind for {pattern}: {note}")
    if not travels:
        print("Nothing of it goes to production; close it with: close abandoned “…”")


def accepted(options):
    me = bridge(options)
    with me.state.only_me():
        delivery = me.accepted(options.to, options.only, options.since, options.wait, options.by)
    print(f"“{delivery['name']}” is accepted at Lovable {short(delivery['revision'])}.")
    _feature(me, delivery)
    print(f"Next: {next_step(me, delivery)}")


def _on_branch(me, delivery):
    print(f"{delivery['branch']} starts from production {short(delivery['production_start'])}, and the feature is staged in\n  {me.project.work / 'production'}\nRead it with git diff --staged there, install what the project needs, commit it with a message in the style of this repository, then: check")


def branch(options):
    me = bridge(options)
    with me.state.only_me():
        if options.existing:
            delivery = me.existing_branch(options.name)
            print(f"{delivery['branch']} is taken over for “{delivery['name']}”, in\n  {me.project.work / 'production'}\nNext: check")
        else:
            _on_branch(me, me.branch(options.name, options.go_on))


def more(options):
    me = bridge(options)
    with me.state.only_me():
        delivery = me.more(options.to, options.only, options.since, options.wait)
    print(f"The correction is staged in {me.project.work / 'production'} on {delivery['branch']}. Read it, commit it, then: check, submit")


def check_(options):
    me = bridge(options)
    with me.state.only_me():
        delivery, names = me.check()
    results = delivery["checks"]["results"]
    print(f"{delivery['branch']} changes {len(names)} file(s), starts from production, and carries nothing that belongs only to Lovable.")
    if not names:
        print("So nothing of the feature is left: production has it already, or it was decided against. Unless you want an empty request: close abandoned “reason”")
    print("Passed: " + "; ".join(command for command, _ in results) if results else "This project has no checks for production; run them yourself, or add them with: project set NAME checks.production '[\"…\"]'")
    print(f"Next: {next_step(me, delivery)}")


def _review(found):
    if found:
        print(f"{found['url'] or 'The request'}: {found['state']}{', it merges by itself when ready' if found.get('auto') and found['state'] == 'open' else ''}")
        for reason in found.get("waiting", []):
            print(f"  waiting: {reason}")
        if found["state"] == "open" and found.get("clean") and not found.get("auto") and not found["waiting"]:
            print("  nothing is missing. When the developer wants it merged: submit --merge now")


def submit(options):
    me = bridge(options)
    body = sys.stdin.read() if options.body_file == "-" else _read(options.body_file) if options.body_file else ""
    with me.state.only_me():
        _, found, refused = me.submit(options.title, body, options.draft, options.merge, options.url)
    _review(found)
    if found and found["state"] == "merged":
        print("Next: finish")
    elif refused:
        raise Undecided(f"It is not merged{'' if options.merge == 'now' else ', and does not merge by itself'}: {refused}")


def review(options):
    me = bridge(options)
    with me.state.only_me():
        delivery, found = me.review(options.merged)
    _review(found)
    if found["state"] == "closed":
        print("It was closed without a merge. If that is a rejection: close rejected “reason”")
    elif delivery["state"] == "merged":
        print("Next: finish")


def finish(options):
    me = bridge(options)
    with me.state.only_me():
        delivery = me.finish(checks=not options.no_checks)
    print(f"“{delivery['name']}” is delivered, and Lovable has what production accepted. The next draft can start.")


def close(options):
    me = bridge(options)
    with me.state.only_me():
        delivery = me.close(options.how, options.reason, options.request)
    print(f"“{delivery['name']}” is closed ({delivery['state']}). The next draft can start.")


def record(options):
    me = bridge(options)
    with me.state.only_me():
        me.state.keep(options.which)
    print(f"The {'record of this machine' if options.which == 'mine' else 'shared record'} is kept. The other one stays in the history of the record.")


def take_back(options):
    me = bridge(options)
    with me.state.only_me():
        delivery = me.take_back(options.id)
    print(f"“{delivery['name']}” is taken out of Lovable main with commit {short(delivery['removed'])}.")


def engine(options):
    project = Projects().get(options.project)
    rules = project.work / "engine.ignore"
    rules.write_text(project.rules()[0], encoding="utf-8")
    environment = {**os.environ, "BRIDGE_LOVABLE": str(project.lovable.path), "BRIDGE_PRODUCTION": str(project.production.path), "BRIDGE_TARGET": project["production"]["branch"], "BRIDGE_RULES": str(rules), "BRIDGE_PRIVATE": "|".join(["lovable-git-bridge", *project["private"]])}
    raise SystemExit(subprocess.run(["bash", str(ROOT / "engine/sync.sh"), options.direction, *options.rest], env=environment).returncode)
