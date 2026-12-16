import 'package:flutter/material.dart';

import '../api.dart';

const _statusColors = {
  'pending_approval': Color(0xFF8A5A00),
  'approved': Color(0xFF2C6FBB),
  'in_progress': Color(0xFF2C6FBB),
  'done': Color(0xFF2F8F5B),
  'rejected': Color(0xFFC2412D),
};

class WorkOrdersScreen extends StatefulWidget {
  const WorkOrdersScreen({super.key});
  @override
  State<WorkOrdersScreen> createState() => _WorkOrdersScreenState();
}

class _WorkOrdersScreenState extends State<WorkOrdersScreen> {
  late Future<List<dynamic>> _future;

  @override
  void initState() {
    super.initState();
    _future = Api.instance.workOrders();
  }

  Future<void> _reload() async {
    setState(() => _future = Api.instance.workOrders());
    await _future;
  }

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<List<dynamic>>(
      future: _future,
      builder: (context, snap) {
        if (snap.hasError) return Center(child: Text('${snap.error}'));
        if (!snap.hasData) return const Center(child: CircularProgressIndicator());
        final items = snap.data!.where((w) => w['status'] != 'done' && w['status'] != 'rejected').toList();
        return RefreshIndicator(
          onRefresh: _reload,
          child: items.isEmpty
              ? ListView(children: const [Padding(padding: EdgeInsets.all(40), child: Center(child: Text('No active work orders')))])
              : ListView.builder(
                  itemCount: items.length,
                  itemBuilder: (_, i) {
                    final w = items[i];
                    final s = w['status'] as String;
                    return ListTile(
                      title: Text(w['draft']['title'] ?? 'WO #${w['id']}', maxLines: 2, overflow: TextOverflow.ellipsis),
                      subtitle: Text(s.replaceAll('_', ' '), style: TextStyle(color: _statusColors[s], fontWeight: FontWeight.w600)),
                      trailing: const Icon(Icons.chevron_right),
                      onTap: () async {
                        await Navigator.push(context, MaterialPageRoute(builder: (_) => WorkOrderDetail(wo: w)));
                        _reload();
                      },
                    );
                  },
                ),
        );
      },
    );
  }
}

class WorkOrderDetail extends StatefulWidget {
  final Map<String, dynamic> wo;
  const WorkOrderDetail({super.key, required this.wo});
  @override
  State<WorkOrderDetail> createState() => _WorkOrderDetailState();
}

class _WorkOrderDetailState extends State<WorkOrderDetail> {
  late Map<String, dynamic> wo = widget.wo;
  final _resolution = TextEditingController();
  String? _error;

  Future<void> _set(String status) async {
    try {
      final r = await Api.instance.setStatus(wo['id'] as int, status, _resolution.text.trim().isEmpty ? null : _resolution.text.trim());
      setState(() {
        wo = r;
        _error = null;
      });
    } catch (e) {
      setState(() => _error = e.toString());
    }
  }

  @override
  Widget build(BuildContext context) {
    final d = wo['draft'] as Map<String, dynamic>;
    final s = wo['status'] as String;
    List<String> list(String k) => ((d[k] ?? []) as List).map((e) => e.toString()).toList();
    return Scaffold(
      appBar: AppBar(title: Text('WO #${wo['id']}')),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        Text(d['title'] ?? '', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
        const SizedBox(height: 4),
        Text('${s.replaceAll('_', ' ')} · est. ${d['estimated_minutes'] ?? '?'} min', style: TextStyle(color: _statusColors[s])),
        if (d['safety_warning'] != null)
          Container(
            margin: const EdgeInsets.only(top: 12),
            padding: const EdgeInsets.all(10),
            color: const Color(0xFFFFF4E0),
            child: Text('⚠ ${d['safety_warning']}', style: const TextStyle(color: Color(0xFF6B4300))),
          ),
        const _H('Steps'),
        for (final (i, step) in list('steps').indexed) Padding(padding: const EdgeInsets.only(bottom: 6), child: Text('${i + 1}. $step')),
        if (list('parts').isNotEmpty) ...[const _H('Parts'), Text(list('parts').join(', '))],
        const _H('Sources'),
        for (final c in (d['citations'] ?? []) as List) Text('[${c['n']}] ${c['title']} p.${c['page']} — ${c['section']}', style: const TextStyle(fontSize: 12)),
        if (wo['review_note'] != null) ...[const _H('Supervisor note'), Text(wo['review_note'])],
        const SizedBox(height: 20),
        if (s == 'pending_approval') const Text('Waiting for supervisor approval — kaam approval ke baad hi shuru karein.', style: TextStyle(color: Colors.black54)),
        if (s == 'approved') FilledButton(onPressed: () => _set('in_progress'), child: const Text('Start work')),
        if (s == 'approved' || s == 'in_progress') ...[
          const SizedBox(height: 12),
          TextField(controller: _resolution, maxLines: 3, decoration: const InputDecoration(labelText: 'What did you actually do?')),
          const SizedBox(height: 8),
          FilledButton(onPressed: () => _set('done'), child: const Text('Mark done')),
        ],
        if (_error != null) Padding(padding: const EdgeInsets.only(top: 8), child: Text(_error!, style: const TextStyle(color: Colors.red))),
      ]),
    );
  }
}

class _H extends StatelessWidget {
  final String text;
  const _H(this.text);
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(top: 18, bottom: 6),
        child: Text(text.toUpperCase(), style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: Colors.black54, letterSpacing: 0.5)),
      );
}
