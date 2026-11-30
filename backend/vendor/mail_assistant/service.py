from datetime import datetime, timedelta, timezone

from .auth import AuthError
from .extractor import ExtractionError
from .mail import Mail, utc_now
from .providers import ProviderError
from .storage import AccountMismatch


class SyncService:
    def __init__(self, settings, store, provider, extractor):
        self.settings, self.store = settings, store
        self.provider, self.extractor = provider, extractor

    async def run(self, job_id):
        job = self.store.get_job(job_id)
        job.status = "running"
        self.store.save_job(job)
        try:
            if self.settings.mode in {"graph", "browser"} and not self.settings.deepseek_api_key:
                raise ProviderError("deepseek_api_key_missing")
            self.store.bind_account(await self.provider.account())
            state = self.store.get_meta("sync_state") or {}
            if state and state.get("lookback_days") != self.settings.lookback_days:
                raise ProviderError("lookback_changed_use_new_data_dir")
            baseline = state.get("baseline") or (
                datetime.now(timezone.utc) - timedelta(days=self.settings.lookback_days)).isoformat()
            if not state:
                self.store.set_meta("sync_state", {"cursor": None, "baseline": baseline,
                                                   "lookback_days": self.settings.lookback_days})
            full_snapshot = not state.get("cursor")
            try:
                batch = await self.provider.fetch(state.get("cursor"), baseline)
            except ProviderError as error:
                if str(error) != "graph_cursor_expired":
                    raise
                # Repeat the original baseline so moving lookback windows cannot omit missed mail.
                batch = await self.provider.fetch(None, baseline)
                full_snapshot = True
            job.fetched = len(batch.messages)
            job.warnings = sorted(set(job.warnings + batch.warnings))
            if full_snapshot and batch.complete_snapshot:
                present = {raw["id"] for raw in batch.messages}
                for prior in self.store.emails():
                    if prior["id"] not in present:
                        self.store.mark_removed(prior["id"])
            for email_id in batch.removed_ids:
                self.store.mark_removed(email_id)
            cutoff = datetime.fromisoformat(baseline.replace("Z", "+00:00"))
            for raw in batch.messages:
                mail = Mail.from_graph(raw, self.settings.max_body_chars)
                # Graph may return read-state changes outside the initial time filter.
                prior = self.store.email(mail.id)
                if datetime.fromisoformat(mail.received_at.replace("Z", "+00:00")) < cutoff and not prior:
                    job.skipped += 1
                elif prior and prior["content_hash"] == mail.content_hash and prior["extraction_status"] == "succeeded":
                    self.store.save_email(mail, reuse=True)
                    job.skipped += 1
                else:
                    try:
                        extraction = await self.extractor.extract(mail)
                        self.store.save_email(mail, extraction)
                        job.processed += 1
                    except ExtractionError as error:
                        self.store.save_email(mail, error=str(error))
                        job.failed += 1
                self.store.save_job(job)
            if not job.failed:
                self.store.set_meta("sync_state", {"cursor": batch.cursor, "baseline": baseline,
                                                   "lookback_days": self.settings.lookback_days})
                if job.warnings:
                    job.status, job.error_code = "partial", "browser_capture_incomplete"
                else:
                    self.store.set_meta("last_successful_sync", utc_now())
                    job.status = "succeeded"
            else:
                # Do NOT advance the delta cursor until failed extractions can be retried.
                job.status, job.error_code = "partial", "extraction_failures_retry_sync"
        except AccountMismatch:
            job.status, job.error_code = "failed", "account_mismatch_use_separate_data_dir"
        except (AuthError, ProviderError) as error:
            job.status, job.error_code = "failed", str(error)
        except Exception:
            # External error responses may include tokens, mail content or personal data.
            job.status, job.error_code = "failed", "unexpected_error"
        finally:
            job.finished_at = utc_now()
            self.store.save_job(job)
