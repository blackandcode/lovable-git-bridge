"""The second half of a delivery: the request in production, its merge, and the way back to Lovable."""
import re
import subprocess

from . import BridgeError, Undecided, host
from .files import differences
from .text import short, some


class Requests:
    """Part of Bridge in flow.py, which has everything up to the checked branch."""

    def submit(self, title="", body="", draft=False, merge="none", url=""):
        """Pushes the branch and opens one request, or goes on with the one that is there. Returns (delivery, request, why it could not be merged)."""
        self.need_online("submit")
        self.look()
        delivery = self.state.need_active("checked", "submitted")
        production, settings = self.project.side("production")
        self.need_own_branch(delivery["branch"])
        head, there = production.commit(f"refs/heads/{delivery['branch']}"), host.of(self.project)
        if not delivery.get("first"):
            own = production("rev-list", "--topo-order", "--reverse", head, f"^{self.tip('production')}").split()
            delivery["first"] = (own or [head])[0]
        known = url or (delivery.get("review") or {}).get("url", "")
        review = None
        if there:
            review = there.view(known) if known else self._request_of(there, delivery)
            if url and not self._holds(there, review, delivery):
                raise BridgeError(f"{url} does not hold the branch {delivery['branch']}")
            if review and review["state"] == "merged":
                late = self._merged(delivery, review)
                if late:
                    raise Undecided("The request was merged already. Next: finish")
                return delivery, review, ""
        if delivery["checks"]["revision"] != head or any(code for _, code in delivery["checks"]["results"]):
            raise Undecided("the branch changed after the last successful check; run: lovable-git-bridge check")
        for text, where in ((title, "the title"), (body, "the description")):
            self._no_private(text, where)
        there_now = self._on_server(delivery["branch"])
        if there_now and production.is_ancestor(head, there_now):
            result = subprocess.CompletedProcess([], 0, "", "")  # a reviewer went on from what was sent
        else:
            result = production.run("push", "-u", settings["remote"], f"refs/heads/{delivery['branch']}:refs/heads/{delivery['branch']}")
        if result.returncode:
            if re.search(r"\[rejected\]|fetch first|non-fast-forward", result.stderr):
                raise Undecided(f"a reviewer committed on {delivery['branch']}. Merge {settings['remote']}/{delivery['branch']} in {self.project.work / 'production'}, then: check, submit")
            raise BridgeError(f"the branch cannot be pushed: {result.stderr.strip()[:500]}")
        delivery["sent"] = head
        delivery["pushes"] = [*delivery.get("pushes", []), {"head": head, "steps": len(delivery["ranges"])}]
        if not there:
            address = known or next(iter(re.findall(r"https?://\S+", result.stderr)), "")
            self.state.move(delivery, "submitted", f"pushed {short(head)}", review={"url": address, "number": "", "state": "open", "by_hand": True})
            if not known:
                self.say(f"The branch is pushed. Open the request by hand{': ' + address if address else ''}, then record it with: submit --url ADDRESS")
            return delivery, None, ""
        if not review or review["state"] == "closed":
            if not title:
                raise BridgeError("a title is needed for the request")
            review = there.create(delivery["branch"], settings["branch"], title, body, draft)
        elif title or body:
            there.update(review, title, body)
        self.state.move(delivery, "submitted", f"{there.word} {review['url']}", review=review)
        refused = ""
        if merge != "none":
            try:
                there.merge(review, when_ready=merge == "when-ready")
            except BridgeError as problem:
                refused = str(problem)
            review = there.view(review["url"])
            self.state.move(delivery, "submitted", f"asked to merge {merge}", review=review)
        return delivery, review, refused

    def _on_server(self, branch):
        """The newest commit of a branch on the server, or "". What the clone remembers of a deleted branch does not count."""
        production, settings = self.project.side("production")
        there = production.line("ls-remote", "--heads", settings["remote"], f"refs/heads/{branch}").split("\t")[0]
        remembered = f"refs/remotes/{settings['remote']}/{branch}"
        if not there and production.commit(remembered):
            production("update-ref", "-d", remembered)
        elif there and not production.commit(there):
            self._fetch("production")
        return there

    def _request_of(self, there, delivery):
        """The request that is open or merged for this branch. An older one with the same name of a branch is not taken for it."""
        for found in there.find(delivery["branch"]):
            if found["state"] != "closed" and self._holds(there, found, delivery):
                return there.view(found["url"])
        return None

    def _holds(self, there, review, delivery):
        """Whether the first commit of the branch is in a request. This is certain, also after a squash and with commits of reviewers."""
        head = self._head_of(there, review)
        return bool(head) and self.project.production.is_ancestor(delivery["first"], head)

    def _head_of(self, there, review):
        """The newest commit of a request, or "" when it cannot be had. The host keeps it, also after the branch is deleted."""
        production, settings = self.project.side("production")
        if review["head"] and not production.commit(review["head"]):
            production.run("fetch", "-q", "--no-tags", "--no-write-fetch-head", settings["remote"], there.heads.format(review["number"]))
        return production.commit(review["head"]) if review["head"] else ""

    def review(self, merged=False):
        """What production says about the request now."""
        self.need_online("review")
        self.look()
        delivery = self.state.need_active()
        if delivery["state"] == "merged":
            return delivery, delivery["review"]
        if not delivery.get("review"):
            raise BridgeError(f"no request is open for “{delivery['name']}” yet; it is in the state {delivery['state']}")
        there, review = host.of(self.project), delivery["review"]
        says = self.ask_host(delivery) if merged else None
        if says and says["state"] != "merged":
            raise BridgeError(f"{there.server} says that this request is {says['state']}: {says['url']}")
        if merged and not says:
            how = self._came_in(delivery)
            if not how:
                raise BridgeError(f"nothing of {delivery['branch']} is in production {short(self.tip('production'))}; it is not merged as far as the files show")
            review = {**review, "state": "merged", "revision": self.tip("production"), "how": how}
        elif there and review.get("url", "").startswith("http"):
            review = there.view(review["url"])
        if review["state"] == "merged":
            self._merged(delivery, review)
        elif review != delivery["review"]:
            self.state.move(delivery, delivery["state"], f"{review['state']}{': ' + '; '.join(review['waiting']) if review.get('waiting') else ''}", review=review)
        return delivery, review

    def _merged(self, delivery, review):
        """The request is merged. A correction that came too late for it is no part of this delivery any more, or `finish` would
        take it for something that production removed. Returns whether something came too late."""
        production, revision = self.project.production, review.get("revision", "")
        if revision and not production.is_ancestor(revision, self.tip("production")):
            self._fetch("production")  # it was merged after the first look
        if revision and not production.is_ancestor(revision, self.tip("production")):
            raise BridgeError(f"the request is merged as {short(revision)}, and {self.project['production']['branch']} does not have it yet; try again in a moment")
        there, pushes = host.of(self.project), delivery.get("pushes") or [{"head": delivery["first"], "steps": len(delivery["ranges"])}]
        last = self._head_of(there, review) if there and review.get("head") else ""
        inside = [push for push in pushes if any(commit and production.is_ancestor(push["head"], commit) for commit in (last, revision))]
        steps = (inside or pushes)[-1]["steps"]
        late = [commit for step in delivery["ranges"][steps:] for commit, *_, own in self.commits_since(step["from"], step["to"]) if not own]
        self.state.move(delivery, "merged", f"merged as {short(revision)}", review=review, ranges=delivery["ranges"][:steps], late=late)
        return self._tell_what_came_late(delivery)

    def _tell_what_came_late(self, delivery):
        production, unsent = self.project.production, self.unsent(delivery)
        if unsent:
            lines = [production.line("log", "-1", "--format=%h  %an: %s", commit) for commit in unsent]
            self.note(f"the request was merged without {len(unsent)} commit(s) that are only on {delivery['branch']} in {production.path}:\n{some(lines, 8)}\nProduction does not have them, and the branch stays there")
        if delivery.get("late"):
            self.note(f"this correction from Lovable came too late for the request: {' '.join(short(commit) for commit in delivery['late'])}. It stays on Lovable main, for a delivery of its own: start NAME, then accepted --only COMMIT")
        return bool(unsent or delivery.get("late"))

    def _came_in(self, delivery):
        """How the sent branch got into production, judged by git alone: merged, squashed (this is a guess), or "" when it did not."""
        production, tip = self.project.production, self.tip("production")
        if production.is_ancestor(delivery["sent"], tip):
            return "merged"
        fork = production.line("merge-base", delivery["sent"], tip)
        sent, there, before = (self.shared("production", commit) for commit in (delivery["sent"], tip, fork))
        changed = [path for paths in differences(before, sent) for path in paths]
        return "squashed" if any(sent.get(path) == there.get(path) for path in changed) and all(before.get(path) != there.get(path) for path in changed) else ""

    def _taken_back(self, delivery):
        """Whether production undid the whole request after its merge."""
        production, tip, revision = self.project.production, self.tip("production"), (delivery.get("review") or {}).get("revision", "")
        if delivery["state"] != "merged" or not revision or revision == tip or not production.commit(delivery["sent"]):
            return False
        fork = production.try_line("merge-base", delivery["sent"], f"{revision}^1")
        if not fork:
            return False
        before, sent, there = (self.shared("production", commit) for commit in (fork, delivery["sent"], tip))
        return sent != before and self.files.as_sent(production, before, sent, there) == before

    def _shared_after(self, delivery):
        """What Lovable main and production have in common once the request is merged: the starting point, and of the feature
        what was really in the branch as it was submitted."""
        lovable, production, there = self.project.lovable, self.project.production, host.of(self.project)
        base, done = self.state.base(), 0
        for push in delivery.get("pushes", []):
            steps, done = delivery["ranges"][done : push["steps"]], max(done, push["steps"])
            if steps and not production.commit(push["head"]) and there:
                self._head_of(there, delivery["review"])  # another machine sent it
            if not steps or not production.commit(push["head"]):
                continue  # then the older starting point stays, and git asks
            whole = base
            for step in steps:
                whole, _ = self.files.combine(lovable, whole, *self.range_files(step))
            sent = self.shared("production", push["head"])
            self.files.carry(production, lovable, sent)
            base = self.files.as_sent(lovable, base, whole, sent)
        return base

    def finish(self, checks=True):
        """After the merge: what production accepted, with every change of the reviewers, goes back to Lovable main."""
        self.need_online("finish")
        delivery, review = self.review()
        if delivery["state"] != "merged":
            by_hand = "" if host.of(self.project) else ". If the developer says that it is: review --merged"
            raise Undecided(f"the request is not merged, it is {review['state']}{': ' + '; '.join(review['waiting']) if review.get('waiting') else ''}{by_hand}")
        if not delivery.get("base_moved") and self._taken_back(delivery):
            raise Undecided(f"the request was merged, and then production took it back. Finishing would remove the feature from Lovable too, so nothing is done. To keep it there for a new delivery: close rejected “reason”. To remove it: the same, then take-back {delivery['id']}")
        if not delivery.get("base_moved"):
            self.state.move(delivery, "merged", "Lovable already has what was delivered", base=self._shared_after(delivery), base_moved=True)
        if self.state.data.get("import"):
            raise Undecided(f"the import is not finished; settle it in {self.project.work / 'lovable'}, then: import --continue, then: finish")
        self.bring_in(checks=checks, finishing=True)
        delivery = self.state.need_active("merged")
        self._tell_what_came_late(delivery)
        self._drop_branch(delivery)
        self.state.move(delivery, "done", f"production {short(self.tip('production'))} is back in Lovable")
        return delivery

    def _drop_branch(self, delivery):
        """Removes the local worktree and branch once GitHub or GitLab has every commit of it."""
        production, settings = self.project.side("production")
        self._clear("production")
        name = delivery.get("branch", "")
        head, remote = production.commit(f"refs/heads/{name}"), production.commit(f"refs/remotes/{settings['remote']}/{name}")
        if head and name != settings["branch"] and production.branch() != name and (head == delivery.get("sent") or remote and production.is_ancestor(head, remote)):
            production("branch", "-q", "-D", name)

    def close(self, how, reason, request=False):
        """Ends a delivery that was not merged. The feature stays on Lovable main and in the record."""
        self.state.refresh(self.online)
        delivery = self.state.need_active()
        address, says = (delivery.get("review") or {}).get("url", ""), self.ask_host(delivery)
        reverted = how == "rejected" and not delivery.get("base_moved") and self._taken_back(delivery)
        if not reverted and (delivery["state"] == "merged" or says and says["state"] == "merged"):
            raise BridgeError("the request of this delivery is merged; run: finish")
        if how == "unaccepted" and delivery["state"] not in ("open", "accepting"):
            raise BridgeError("the draft is accepted, and its commits are recorded; close it as rejected or abandoned")
        if how != "unaccepted" and delivery["state"] == "accepting":
            raise BridgeError("acceptance was begun, and its outcome is not recorded. Look at the draft in Lovable, then: accepted, or, if Lovable says that it was not accepted: close unaccepted “reason”")
        if says and says["state"] == "open" and request:
            host.of(self.project).close(says)
        elif address and not reverted and (not says or says["state"] == "open"):
            self.note(f"the request is {'still open' if says else 'perhaps still open'}, and somebody could merge it: {address}. Close it there, or the next time with: close … --request")
        self._drop_branch(delivery)
        self.state.move(delivery, "abandoned" if how in ("abandoned", "unaccepted") else "rejected", reason, reverted=reverted)
        if delivery["ranges"]:
            self.say("The feature is still on Lovable main, and an import does not overwrite it. " + ("No other request takes it along." if how == "rejected" else "Only `start NAME --everything` would take it along."))
        return delivery

    def take_back(self, delivery_id):
        """Removes a rejected feature from Lovable main, as a new commit. Later work stays."""
        self.need_online("take-back")
        self.look()
        delivery = self._given_up(delivery_id)
        if any(step["from"].startswith("tree:") for step in delivery["ranges"]):
            raise BridgeError("this delivery was everything on Lovable main; take single changes back in Lovable instead")
        self._need_no_import()
        lovable, settings = self.project.side("lovable")
        base = self.state.base()
        whole, unsure = self._with(base, delivery["ranges"])
        builds = "so it cannot be taken out by itself. Ask Lovable to remove it. In the way:"
        if unsure:
            raise Undecided(f"production changed the same places since then, {builds}\n{some(sorted(unsure))}")
        worktree = self._open_worktree("lovable", "--detach", str(self.project.work / "lovable"), self.tip("lovable"))
        conflicts = self.files.put_on(worktree, whole, base)  # to what production has now, not to its older text
        if conflicts:
            self._clear("lovable", keep=False)
            raise Undecided(f"later work on Lovable main builds on this feature, {builds}\n{some(conflicts)}")
        message = f"Take back: {delivery['name']}"
        if worktree.run("diff", "--cached", "--quiet").returncode:
            worktree("commit", "-q", "--no-verify", "-m", message)
            worktree("push", "-q", "--no-verify", settings["remote"], f"HEAD:refs/heads/{settings['branch']}")
            revision = worktree.commit("HEAD")
            self._fetch("lovable")
        else:  # it is out already: an earlier run was interrupted before it could write that down
            revision = next((commit for commit, _, _, subject, own in reversed(self.commits_since(delivery["revision"])) if subject == message and not own), self.tip("lovable"))
        self._clear("lovable")
        self.state.move(delivery, delivery["state"], f"taken back from Lovable main as {short(revision)}", removed=revision)
        self._follow("lovable")
        return delivery
