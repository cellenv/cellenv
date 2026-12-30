// English text for the console. Same keys as ko.ts.
export const CHECK_LABEL: Record<string, string> = {
  HEALTH: 'Culture health', CHANNELS: 'Channels', AMPLITUDE: 'Amplitude', WIDTH: 'Pulse width', RATE: 'Rate',
  RUN_BUDGET: 'Charge per run', CULTURE_BUDGET: 'Culture charge today', CULTURE_UNAVAILABLE: 'Culture', CULTURE_DEGRADED: 'Culture health', TEMPLATE_HELD: 'Held after activity drop', SPEC_INVALID: 'Input',
  REAL_ACCESS: 'Real device access', QUOTA_EXCEEDED: 'Monthly quota',
  VALIDATION_REQUIRED: 'Device validation', LOOP_TOO_SLOW: 'Round trip', PLACEMENT_INVALID: 'Film placement', PLACEMENT_REQUIRED: 'Film placement', ARRAY_CHANGED: 'Array changed',
}

export const REASON: Record<string, { text: string; fix: string; wide?: boolean }> = {
  SPEC_INVALID: { text: 'Some values do not match the template.', fix: 'Fix the values listed in the workbench\'s safety panel.', wide: true },
  SAFETY_ENVELOPE: { text: 'A value exceeds a safety policy limit.', fix: 'Bring it within the limits in the workbench safety panel.' },
  CHANNELS: { text: 'A blocked channel is included, or too many channels are used at once.', fix: 'Remove the blocked channels or use fewer.' },
  AMPLITUDE: { text: 'The amplitude exceeds the limit.', fix: 'Lower the amplitude to the limit.' },
  WIDTH: { text: 'The pulse width exceeds the limit or does not fall on an allowed step.', fix: 'Pick a value on an allowed step within the limit.' },
  RATE: { text: 'The stimulation rate per channel exceeds the limit.', fix: 'Increase the interval between pulses.' },
  RUN_BUDGET: { text: 'The total charge of this run exceeds the limit.', fix: 'Reduce the number of trials.' },
  CULTURE_BUDGET: { text: 'This culture would exceed its charge limit for today.', fix: 'Pick another culture or run it tomorrow.' },
  CULTURE_UNAVAILABLE: { text: 'The culture cannot be used for experiments right now.', fix: 'Pick an active culture.' },
  HEALTH: { text: 'The culture health score is low, so the limits were reduced.', fix: 'Let it rest and try again, or pick another culture.' },
  NO_ELIGIBLE_CULTURE: { text: 'No culture is available for this experiment.', fix: 'Ask an operator to register a culture.' },
  HW_REJECTED: { text: 'The device agent rejected it in its own check.', fix: 'Check the device limits.' },
  TEMPLATE_MISMATCH: { text: 'The device agent does not have this template version.', fix: 'Update the agent.' },
  SIGNATURE_INVALID: { text: 'The device agent could not check the signature on the assignment from the gateway.', fix: 'Give the server (CELLENV_GATEWAY_KEY) and the agent the same gateway key.' },
  CULTURE_DEGRADED: { text: 'The culture health score is below 0.5, so it takes no experiments.', fix: 'Pick another culture or ask the lab to check it.' },
  TEMPLATE_HELD: { text: 'An earlier run left this culture much less active, so this template is on hold for it.', fix: 'An operator checks the culture and releases the hold.' },
  LEASE_EXPIRED: { text: 'The reserved time ran out and the device stopped by itself.', fix: 'Reduce the trials or reserve more time.' },
  STUDY_MISMATCH: { text: 'This run would depart from the protocol the study registered.', fix: 'Submit it as registered, or preregister another study.' },
  STUDY_EMPTY: { text: 'This study has no finished run yet.', fix: 'Finish at least one run in an arm, then try again.' },
  APPROVAL_REQUIRED: { text: 'Preregistration needs an ethics approval number and its dates.', fix: 'Enter the approval number and its start and end dates.' },
  APPROVAL_EXPIRED: { text: 'The ethics approval has run out.', fix: 'Register the renewed approval, then submit again.' },
  ANALYSIS_UNAVAILABLE: { text: 'There are too few runs to estimate the difference between arms.', fix: 'Add more runs to each arm, then look again.', wide: true },
  LAKE_UNAVAILABLE: { text: "The study's data could not be gathered for export.", fix: 'Check that every run still has its result files, and tell an operator if it continues.', wide: true },
  STUDY_CLOSED: { text: 'A closed study takes no more runs.', fix: 'Preregister a new study.' },
  STUDY_COMPLETE: { text: 'Every arm already has the runs it planned for.', fix: 'Move on to the analysis, or preregister a new study.' },
  AGENT_LOST: { text: 'The device agent was disconnected for more than 30 minutes.', fix: 'Check the device connection. It is not rerun automatically.' },
  INTERRUPTED: { text: 'The server restarted during the run.', fix: 'Check the culture, then submit again.' },
  AUDIT_BROKEN: { text: 'The pulse audit log of the result could not be verified.', fix: 'Do not use the result; tell an operator.' },
  RESULT_CORRUPT: { text: 'The result files are damaged.', fix: 'Tell an operator.' },
  CANCELLED: { text: 'Stopped on request. Whatever it measured before then is kept.', fix: '' },
  TEMPLATE_CHANGED: { text: 'The template version on the server changed after submission.', fix: 'Submit again with the same settings.' },
  INTERNAL: { text: 'Internal server error.', fix: 'Check the logs.' },
  REAL_ACCESS: { text: 'Real devices are not available to you yet.', fix: 'Run on the simulator first, or check your access request.' },
  QUOTA_EXCEEDED: { text: 'The monthly quota has been reached.', fix: 'Ask your organization admin to raise it.', wide: true },
  DECLARATION_REQUIRED: { text: 'This device has no declared spec, so a validation would have nothing to compare it against.', fix: 'Register the array, channel count and calls on the device page, then run the validation.' },
  VALIDATION_REQUIRED: { text: 'This device has no validation record that still stands, or the record did not measure the round trip.', fix: 'Run the device validation template once from the Workbench, then submit again.' },
  LOOP_TOO_SLOW: { text: 'This device answers more slowly than this run decides.', fix: 'Lengthen the window, or run it on a faster device. Validating it again will not make it faster.', wide: true },
  PLACEMENT_INVALID: { text: 'The film cannot be placed on this device.', fix: 'Move the holes marked, or place the film again, and submit.', wide: true },
  PLACEMENT_REQUIRED: { text: 'This study registered a film, so a run under it says where the film sits.', fix: 'Lay the film on the array and submit again.', wide: true },
  ARRAY_CHANGED: { text: 'The device was rewired while the run waited, so it was not run.', fix: 'Place the film again and submit.', wide: true },
  REPLAY_DEVICE: { text: 'A device that replays a recording cannot fill a study arm.', fix: 'Run the replay on its own, and fill the arm from a real device or the simulator.' },
  BUSY: { text: 'The device is busy with another run, so this one went back to the queue.', fix: 'Wait for its turn, or pick another device.' },
  NOT_FOUND: { text: 'What you asked for is not there.', fix: 'Pick it from the list again; it may have been deleted meanwhile.', wide: true },
  CONFLICT: { text: 'That cannot be done in the current state.', fix: 'Reload to see the current state, then try again.', wide: true },
  BAD_REQUEST: { text: 'Something in the request is missing or wrong.', fix: 'Check the values and submit again.', wide: true },
  FORBIDDEN: { text: 'Your role cannot do this.', fix: 'Ask an operator for access.', wide: true },
  UNAUTHENTICATED: { text: 'You need to sign in.', fix: 'Sign in again.', wide: true },
  RATE_LIMITED: { text: 'Too many requests.', fix: 'Try again shortly.', wide: true },
  TOO_LARGE: { text: 'The file or request is too large.', fix: 'Send it in smaller pieces.', wide: true },
  UNAVAILABLE: { text: 'The server cannot take requests right now.', fix: 'Try again shortly; tell an operator if it keeps happening.', wide: true },
  ERROR: { text: 'The request did not go through.', fix: 'Try again, and tell an operator if it keeps happening.', wide: true },
}

export const STATE: Record<string, string> = {
  QUEUED: 'Queued', ASSIGNED: 'Assigned', RUNNING: 'Running', COMPLETED: 'Completed', FAILED: 'Failed', REJECTED: 'Rejected', CANCELLED: 'Stopped',
}
export const STAGE: Record<string, string> = {
  preflight: 'Preflight', submit: 'Submit', assign: 'Assign', admit: 'Device check', progress: 'Progress', result: 'Result',
  cancel: 'Stop', health: 'Culture', policy: 'Policy', device: 'Device', audit: 'Audit log', study: 'Study',
}
export const ROLE: Record<string, string> = { researcher: 'Researcher', approver: 'Approver', operator: 'Operator', admin: 'Admin' }
export const LAYER: Record<string, string> = { device: 'Device', lab: 'Lab', project: 'Project', template: 'Template', health: 'Health score',
  organization: 'Organization', billing: 'Usage' }
export const ITEM: Record<string, string> = {
  max_amplitude_ua: 'Max amplitude', max_width_us: 'Max pulse width', max_pulses_per_channel_per_s: 'Max rate per channel',
  max_channels_per_stim: 'Channels per pulse', blocked_channels: 'Blocked channels', max_charge_per_run_nc: 'Charge per run',
  max_charge_per_culture_day_nc: 'Charge per culture per day', width_step_us: 'Pulse width step', channel_count: 'Channel count',
}
export const VALIDATION_ITEM: Record<string, string> = {
  device_spec: 'Device spec', placement: 'Film placement', limits: 'Limits refused', round_trip: 'Round trip',
  evoked: 'Evoked response', activity: 'Spontaneous activity',
}
export const VERDICT: Record<string, string> = { unclear: 'Unclear', pass: 'Pass', fail: 'Fail', incomplete: 'Inconclusive', not_run: 'Not run' }

export const TEMPLATE_TITLE: Record<string, string> = {
  baseline: 'Spontaneous activity', stim_response: 'Stimulus response', reservoir_features: 'Reservoir features',
  activity_clamp: 'Activity clamp (closed loop)', validation: 'Device validation',
}

export const PARAM: Record<string, string> = {
  channels: 'Stimulation channels', amplitude_ua: 'Amplitude', width_us: 'Pulse width', trials: 'Trials', iti_s: 'Inter-trial interval',
  window_ms: 'Response window', record: 'Save raw recording', baseline_s: 'Baseline before and after', duration_s: 'Recording time', inputs: 'Input vectors', input_channels: 'Input channels',
  encoding: 'Encoding', threshold: 'Threshold', max_pulses: 'Max pulses', stim_window_ms: 'Stimulation window', bins: 'Time bins', rest_ms: 'Rest',
  sense_channels: 'Sense channels', target_spikes: 'Target spikes per window',
  channel: 'Channel to check on', declared: 'Declared device spec', round_trip_n: 'Round-trip repeats',
  observe_ms: 'One observation', decide_every_ms: 'Decision interval', position_um: 'Hole-to-electrode limit',
  confirmed_by: 'Confirmed by', seed: 'Random seed',
}

/** Empty here: the server's own descriptions are already in English. */
export const TEMPLATE_ABOUT: Record<string, string> = {}
export const PARAM_ABOUT: Record<string, string> = {}
export const CHOICE: Record<string, string> = {}
