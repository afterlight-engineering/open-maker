// The same scan as rays.through, keeping only the actual hits instead of all
// triangle and line combinations. Compile with -ffp-contract=off to round
// each operation separately, as NumPy does.
#ifdef _WIN32
#define PUBLIC __declspec(dllexport)
#else
#define PUBLIC __attribute__((visibility("default")))
#endif

typedef struct {
    double where;
    int face;  // negative on the way in, numbered from one
    int next;  // zero ends the list
} Hit;

static int first(const double *values, int n, double low) {
    int at = 0;
    while (at < n) {
        int middle = at + (n - at) / 2;
        if (values[middle] < low) at = middle + 1;
        else n = middle;
    }
    return at;
}

static double small(double x, double y, double z) {
    double a = x < y ? x : y;
    return a < z ? a : z;
}

PUBLIC int trace(const double *mesh, int faces, int axis,
                 const double *u, int width, const double *v, int height,
                 int *heads, Hit *hits, int capacity,
                 long long *line, double *begin, double *end, int *into, int *out) {
    int a = (axis + 1) % 3, b = (axis + 2) % 3;
    int used = 0;
    for (int f = 1; f <= faces; f++, mesh += 9) {
        double x = mesh[a], y = mesh[b];
        double dx = mesh[a+3] - x, dy = mesh[b+3] - y;
        double ex = mesh[a+6] - x, ey = mesh[b+6] - y;
        double area = dx * ey - ex * dy;
        if (area >= -1e-12 && area <= 1e-12) continue;
        double x0 = small(x, mesh[a+3], mesh[a+6]), x1 = -small(-x, -mesh[a+3], -mesh[a+6]);
        double y0 = small(y, mesh[b+3], mesh[b+6]), y1 = -small(-y, -mesh[b+3], -mesh[b+6]);
        if (x1 < u[0] || y1 < v[0] || x0 > u[width-1] || y0 > v[height-1]) continue;
        int left = first(u, width, x0);
        for (int j = first(v, height, y0); j < height && v[j] <= y1; j++) {
            double pv = v[j] - y;
            for (int i = left; i < width && u[i] <= x1; i++) {
                double pu = u[i] - x;
                double second = (pu * ey - ex * pv) / area;
                double third = (dx * pv - pu * dy) / area;
                if (!(second >= 0 && third >= 0 && second + third <= 1)) continue;
                double at = mesh[axis] + second * (mesh[axis+3] - mesh[axis]) + third * (mesh[axis+6] - mesh[axis]);
                // In distance order. At a touching face leave before entering,
                // and otherwise keep the original order of the triangles.
                int *link = heads + j * width + i;
                int walked = 0;
                while (*link) {
                    Hit *prior = hits + *link;
                    if (prior->where > at || (prior->where == at && prior->face < 0 && area > 0)) break;
                    if (++walked > 64) return -1;  // use NumPy's sort for deep stacks
                    link = &prior->next;
                }
                if (++used >= capacity) return -1;
                hits[used] = (Hit){at, area < 0 ? -f : f, *link};
                *link = used;
            }
        }
    }

    // Union of the solids on each line. Discard the entire line on a
    // mismatched seam, even if some complete stretches came before it.
    int n = 0;
    for (int i = 0; i < width * height; i++) {
        int start = n, depth = 0;
        for (int h = heads[i]; h; h = hits[h].next) {
            if (hits[h].face < 0) {
                if (depth++ == 0) {
                    line[n] = i;
                    begin[n] = hits[h].where;
                    into[n] = -hits[h].face - 1;
                }
            } else {
                if (--depth < 0) break;
                if (!depth) {
                    end[n] = hits[h].where;
                    out[n] = hits[h].face - 1;
                    n++;
                }
            }
        }
        if (depth) n = start;
    }
    return n;
}

// Both lists of stretches are already sorted by line and then by distance.
// Merge them, taking the first part first on ties. Only neighbours from
// different parts on the same line can contribute to a fit.
PUBLIC int neighbours(const long long *a, const double *x, int m,
                      const long long *b, const double *y, int n,
                      int *left, int *right) {
    int i = 0, j = 0, found = 0, prior = -1;
    long long last = -1;
    while (i < m || j < n) {
        int first_part = j == n || (i < m && (a[i] < b[j] || (a[i] == b[j] && x[i] <= y[j])));
        long long line = first_part ? a[i] : b[j];
        int at = first_part ? i++ : m + j++;
        if (last == line && (prior < m) != first_part) {
            left[found] = prior;
            right[found++] = at;
        }
        last = line;
        prior = at;
    }
    return found;
}

#ifdef _WIN32
// This library has no runtime to initialise.
int _DllMainCRTStartup(void *instance, unsigned long reason, void *reserved) {
    return 1;
}
#endif
