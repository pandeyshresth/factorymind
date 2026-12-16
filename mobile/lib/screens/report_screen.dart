import 'package:flutter/material.dart';

import '../api.dart';
import 'machine_picker.dart';

class ReportScreen extends StatefulWidget {
  final VoidCallback onDrafted;
  const ReportScreen({super.key, required this.onDrafted});
  @override
  State<ReportScreen> createState() => _ReportScreenState();
}

class _ReportScreenState extends State<ReportScreen> {
  final _desc = TextEditingController();
  final _code = TextEditingController();
  int? _machineId;
  bool _busy = false;
  String? _error;

  Future<void> _submit() async {
    if (_machineId == null || _desc.text.trim().length < 3) {
      setState(() => _error = 'Choose a machine and describe the problem');
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final inc = await Api.instance.createIncident(_machineId!, _desc.text.trim(), _code.text.trim());
      await Api.instance.draft(inc['id'] as int);
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Incident reported. Work order draft sent to supervisor for approval.')));
      _desc.clear();
      _code.clear();
      widget.onDrafted();
    } catch (e) {
      setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return ListView(padding: const EdgeInsets.all(16), children: [
      const Text('Report a problem', style: TextStyle(fontSize: 20, fontWeight: FontWeight.bold)),
      const SizedBox(height: 4),
      const Text('The AI agent will draft a work order from the manuals and past repairs.', style: TextStyle(color: Colors.black54)),
      const SizedBox(height: 16),
      MachinePicker(value: _machineId, onChanged: (v) => setState(() => _machineId = v)),
      const SizedBox(height: 12),
      TextField(controller: _code, decoration: const InputDecoration(labelText: 'Fault code (optional), e.g. E-217')),
      const SizedBox(height: 12),
      TextField(controller: _desc, maxLines: 4, decoration: const InputDecoration(labelText: "What's happening?")),
      if (_error != null) Padding(padding: const EdgeInsets.only(top: 8), child: Text(_error!, style: const TextStyle(color: Colors.red))),
      const SizedBox(height: 16),
      FilledButton.icon(
        onPressed: _busy ? null : _submit,
        icon: const Icon(Icons.send),
        label: Text(_busy ? 'Agent drafting…' : 'Report + draft work order'),
      ),
      const SizedBox(height: 8),
      const Text('Photo diagnosis (vision model) is a "Could" feature on the roadmap.', style: TextStyle(fontSize: 11, color: Colors.black45)),
    ]);
  }
}
