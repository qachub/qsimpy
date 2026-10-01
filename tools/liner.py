import pandas as pd
import matplotlib.pyplot as plt
import matplotlib

matplotlib.use('TkAgg')


# Load data
path = './tools/log.csv'
df = pd.read_csv(path)

# Filter only successful executions
df = df[df['Success'] == True]

xlabel = "Simulation time (s)"
ylabel = "Node"
title = "Execution timeline"

plt.figure(figsize=(12, 6))

for _, row in df.iterrows():
    start = row['St_T']
    end   = row['Fin_T']
    nid   = row['Nid']
    tid   = row['Tid']


    plt.plot([start, end], [nid, nid], marker='.',ms=6)

    mid_time = (start + end) / 2
    plt.text(
        mid_time,
        nid + 0.05,
        f"T:{tid}",
        ha='center',
        va='bottom',
        fontsize=8
    )

    plt.text(
        mid_time,
        nid - 0.08,
        f"q:{row['Qbits']}",
        ha='center',
        va='top',
        fontsize=7,
        color='blue'
    )

nodes = df[['Nid', 'NQB']].drop_duplicates().sort_values('Nid')

yticks = nodes['Nid']
ylabels = [
    f"id:{row['Nid']}, qb:{row['NQB']}"
    for _, row in nodes.iterrows()
]

plt.yticks(yticks, ylabels)

plt.xlabel(xlabel)
plt.ylabel(ylabel)
plt.title(title)
plt.grid(True, axis='x', linestyle='--', alpha=0.6)

plt.tight_layout()
plt.show()
