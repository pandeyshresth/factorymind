import 'package:flutter/material.dart';
import 'package:speech_to_text/speech_to_text.dart';

import '../api.dart';
import 'machine_picker.dart';

class AskScreen extends StatefulWidget {
  const AskScreen({super.key});
  @override
  State<AskScreen> createState() => _AskScreenState();
}

class _AskScreenState extends State<AskScreen> {
  final _q = TextEditingController();
  final _speech = SpeechToText();
  final List<Map<String, dynamic>> _turns = [];
  int? _machineId;
  bool _busy = false;
  bool _listening = false;

  Future<void> _ask() async {
    final q = _q.text.trim();
    if (q.isEmpty) return;
    setState(() {
      _busy = true;
      _turns.add({'q': q});
      _q.clear();
    });
    try {
      final a = await Api.instance.chat(q, _machineId);
      setState(() => _turns.last['a'] = a);
    } catch (e) {
      setState(() => _turns.last['err'] = e.toString());
    } finally {
      setState(() => _busy = false);
    }
  }

  Future<void> _toggleVoice() async {
    if (_listening) {
      await _speech.stop();
      setState(() => _listening = false);
      return;
    }
    final ok = await _speech.initialize();
    if (!ok) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Voice input not available')));
      return;
    }
    setState(() => _listening = true);
    // en_IN works well for both English and Hinglish speech
    await _speech.listen(localeId: 'en_IN', onResult: (r) {
      setState(() => _q.text = r.recognizedWords);
      if (r.finalResult) setState(() => _listening = false);
    });
  }

  @override
  Widget build(BuildContext context) {
    return Column(children: [
      Padding(
        padding: const EdgeInsets.fromLTRB(12, 12, 12, 0),
        child: MachinePicker(value: _machineId, allowAll: true, onChanged: (v) => setState(() => _machineId = v)),
      ),
      Expanded(
        child: _turns.isEmpty
            ? const Center(child: Padding(padding: EdgeInsets.all(24), child: Text('Type or speak the machine problem.\nThe answer comes from the manuals, with page citations.', textAlign: TextAlign.center, style: TextStyle(color: Colors.black54))))
            : ListView.builder(
                padding: const EdgeInsets.all(12),
                itemCount: _turns.length,
                itemBuilder: (_, i) => _TurnView(turn: _turns[i]),
              ),
      ),
      SafeArea(
        top: false,
        child: Padding(
          padding: const EdgeInsets.all(8),
          child: Row(children: [
            IconButton(onPressed: _toggleVoice, icon: Icon(_listening ? Icons.mic : Icons.mic_none, color: _listening ? Colors.red : null)),
            Expanded(child: TextField(controller: _q, decoration: const InputDecoration(hintText: 'Describe the problem…', isDense: true), onSubmitted: (_) => _ask())),
            const SizedBox(width: 8),
            FilledButton(onPressed: _busy ? null : _ask, child: _busy ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2)) : const Text('Ask')),
          ]),
        ),
      ),
    ]);
  }
}

class _TurnView extends StatelessWidget {
  final Map<String, dynamic> turn;
  const _TurnView({required this.turn});

  @override
  Widget build(BuildContext context) {
    final a = turn['a'] as Map<String, dynamic>?;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Align(
        alignment: Alignment.centerRight,
        child: Container(
          margin: const EdgeInsets.only(bottom: 8, left: 40),
          padding: const EdgeInsets.all(10),
          decoration: BoxDecoration(color: const Color(0xFF17201D), borderRadius: BorderRadius.circular(10)),
          child: Text(turn['q'], style: const TextStyle(color: Colors.white)),
        ),
      ),
      if (turn['err'] != null) Text(turn['err'], style: const TextStyle(color: Colors.red)),
      if (a == null && turn['err'] == null) const Padding(padding: EdgeInsets.all(8), child: Text('Searching manuals…', style: TextStyle(color: Colors.black54))),
      if (a != null)
        Card(
          margin: const EdgeInsets.only(bottom: 16),
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text((a['answer'] as String).replaceAll('**', '')),
              if (a['safety_warning'] != null)
                Container(
                  margin: const EdgeInsets.only(top: 10),
                  padding: const EdgeInsets.all(10),
                  decoration: BoxDecoration(color: const Color(0xFFFFF4E0), borderRadius: BorderRadius.circular(8), border: Border.all(color: const Color(0xFFF1C46B))),
                  child: Text('⚠ ${a['safety_warning']}', style: const TextStyle(color: Color(0xFF6B4300))),
                ),
              for (final c in (a['citations'] as List))
                ExpansionTile(
                  tilePadding: EdgeInsets.zero,
                  title: Text('[${c['n']}] ${c['title']} — p.${c['page']}', style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
                  subtitle: Text(c['section'] ?? '', style: const TextStyle(fontSize: 12)),
                  children: [Text('${c['snippet']}…', style: const TextStyle(fontSize: 12, color: Colors.black54))],
                ),
            ]),
          ),
        ),
    ]);
  }
}
