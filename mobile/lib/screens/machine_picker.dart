import 'package:flutter/material.dart';

import '../api.dart';

class MachinePicker extends StatefulWidget {
  final int? value;
  final bool allowAll;
  final ValueChanged<int?> onChanged;
  const MachinePicker({super.key, required this.value, required this.onChanged, this.allowAll = false});
  @override
  State<MachinePicker> createState() => _MachinePickerState();
}

class _MachinePickerState extends State<MachinePicker> {
  List<dynamic> _machines = [];

  @override
  void initState() {
    super.initState();
    Api.instance.machines().then((m) => setState(() => _machines = m)).catchError((_) {});
  }

  @override
  Widget build(BuildContext context) {
    return DropdownButtonFormField<int?>(
      value: widget.value,
      isDense: true,
      decoration: const InputDecoration(labelText: 'Machine'),
      items: [
        if (widget.allowAll) const DropdownMenuItem<int?>(value: null, child: Text('All machines')),
        for (final m in _machines) DropdownMenuItem<int?>(value: m['id'] as int, child: Text('${m['name']} · ${m['type']}')),
      ],
      onChanged: widget.onChanged,
    );
  }
}
