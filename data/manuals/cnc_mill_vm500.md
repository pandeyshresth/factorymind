# VM-500 Vertical CNC Milling Machine — Maintenance and Troubleshooting Manual (sample manual for the FactoryMind demo, not a real vendor document)

1. Safety Before Maintenance

Always stop the spindle, press the emergency stop and apply lockout/tagout (LOTO) on the main breaker before opening any electrical panel or guarding. The spindle drive stores energy in its DC bus capacitors; wait at least 5 minutes after power-off and verify zero voltage with a meter before touching terminals. Wear safety glasses and cut-resistant gloves when handling tools.

Only qualified electricians may work inside the 415 V electrical cabinet. Technicians must get supervisor confirmation before any spindle removal or replacement.

2. Daily and Weekly Checks

Daily: check coolant level in the sight glass (keep between MIN and MAX), check way-lube reservoir, clean chips from the table and enclosure, and listen for unusual spindle noise during warm-up.

Weekly: clean the coolant tank filter screen, check air pressure at the regulator (should read 5.5 to 6.5 bar), inspect way covers for damage, and verify the tool changer arm clamps tools firmly.

<!-- page -->

3. Fault Code E-101 Spindle Overheat

Symptom: alarm E-101 appears and the spindle stops. The spindle housing feels hot and the spindle temperature reading is above 70 C.

Likely causes: spindle chiller not running or low on coolant; clogged chiller filter; running at high RPM with heavy load for long periods; worn spindle bearings causing friction.

Fix steps:
Step 1. Let the spindle cool for at least 20 minutes with the chiller running.
Step 2. Check the chiller coolant level and top up with the specified 50/50 coolant mix.
Step 3. Clean or replace the chiller filter (part VM-CF-20).
Step 4. Confirm the chiller fan is spinning and the condenser fins are clean.
Step 5. Run the spindle warm-up program at 1000 RPM for 10 minutes and monitor temperature.
If the alarm returns within one shift, bearings may be worn. Spindle bearing replacement is a supervisor-approved job that requires lockout/tagout.

4. Fault Code E-217 Spindle Overload and Overstrain

Symptom: alarm E-217, spindle load meter above 120 percent, torque spikes, chatter marks on the part.

Likely causes: dull or worn cutting tool; feed rate or depth of cut too high for the material; wrong tool for the material; chip packing in the flutes.

Fix steps:
Step 1. Stop the program and retract the tool.
Step 2. Inspect the cutting edge under light. Replace the tool if edges are chipped or worn beyond 0.2 mm flank wear.
Step 3. Reduce feed rate by 20 percent and depth of cut by 30 percent, then rerun.
Step 4. Increase coolant flow to the cutting zone to clear chips.
Step 5. Record the tool wear minutes in the tool life table.
High tool wear combined with high torque is the most common cause of overstrain failures. Replace tools before they exceed 200 minutes of cutting time.

<!-- page -->

5. Fault Code E-305 Heat Dissipation Failure

Symptom: process temperature rises close to ambient air temperature difference below 9 K, machine slows, alarm E-305.

Likely causes: blocked cabinet cooling fans, dirty heat exchanger, coolant concentration too low, operation at low spindle speed under heavy load.

Fix steps:
Step 1. Check that both cabinet fans run. Replace a failed fan (part VM-FAN-12).
Step 2. Clean the heat exchanger fins with compressed air from the inside out.
Step 3. Measure coolant concentration with a refractometer; target is 6 to 8 percent.
Step 4. Avoid running below 1400 RPM under high torque for long periods.

6. Fault Code E-410 Low Coolant Level

Symptom: alarm E-410, coolant pump runs dry and makes a whining noise.

Fix steps:
Step 1. Stop the coolant pump immediately to avoid damage.
Step 2. Refill the tank with premixed coolant to the MAX line.
Step 3. Check hoses and fittings for leaks.
Step 4. Restart the pump and verify flow at the nozzle.
If the coolant pump motor is hot or tripping, isolate power with lockout/tagout before inspecting it.

<!-- page -->

7. Fault Code E-520 Axis Servo Alarm

Symptom: X, Y or Z axis stops with alarm E-520, following error too large.

Likely causes: obstruction on the way covers, lack of way lubrication, loose ball screw coupling, servo cable damage.

Fix steps:
Step 1. Press reset and jog the axis slowly in the opposite direction.
Step 2. Check the way-lube reservoir and run a manual lube cycle.
Step 3. Remove chips or debris from the way covers.
Step 4. Inspect the servo cable for cuts near the cable carrier.
Step 5. If the coupling is loose, tighten the clamp screws to 12 Nm with power locked out.

8. Tool Changer Problems

If the tool changer drops a tool or fails to clamp, check air pressure first (5.5 to 6.5 bar). Clean the spindle taper and the tool holder taper with a lint-free cloth. Replace the drawbar disc springs if clamping force is below specification.
