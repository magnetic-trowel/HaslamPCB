# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Constants shared by haslamq's modules."""
GB = 1 << 30
TICK = 2.0
MEM_BINS = 20
CANCELLING = "cancelled: stopping"   # note of a cancelled running job until the daemon has stopped it
# a job that exits with this code says its failure is deterministic (sysexits EX_DATAERR: its input is wrong): an
# auto-retry would only repeat it, so --retries does not apply (haslamq retry still requeues it by hand)
FINAL_RC = 65
