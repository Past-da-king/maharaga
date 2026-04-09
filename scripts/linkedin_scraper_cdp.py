"""
LinkedIn Profile Scraper - Uses your existing Chrome via CDP
Connects to Chrome running with --remote-debugging-port=9222
No login needed - uses your already-logged-in session.

Usage:
    python linkedin_scraper.py "John Doe"
    python linkedin_scraper.py "John Doe" --full
    python linkedin_scraper.py --url "https://www.linkedin.com/in/benvanrooyen/"
"""

import asyncio
import json
import os
import sys
import argparse
from datetime import datetime
from pathlib import Path

# Output directory
OUTPUT_DIR = Path("linkedin_profiles")
OUTPUT_DIR.mkdir(exist_ok=True)

CDP_URL = "http://localhost:9222"


async def connect_to_chrome():
    """Connect to existing Chrome via CDP"""
    try:
        from playwright.async_api import async_playwright
        p = await async_playwright().start()
        browser = await p.chromium.connect_over_cdp(CDP_URL)
        context = browser.contexts[0]
        page = context.pages[0] if context.pages else await context.new_page()
        return p, browser, page
    except ImportError:
        print("Install playwright first: pip install playwright")
        print("Then run: playwright install chromium")
        sys.exit(1)
    except Exception as e:
        print(f"Cannot connect to Chrome at {CDP_URL}")
        print(f"Make sure Chrome is running with: --remote-debugging-port=9222")
        print(f"Error: {e}")
        sys.exit(1)


async def search_linkedin(page, name):
    """Search for a person on LinkedIn"""
    search_url = f"https://www.linkedin.com/search/results/people/?keywords={name.replace(' ', '%20')}&origin=GLOBAL_SEARCH_HEADER"
    print(f"[*] Searching for: {name}")
    await page.goto(search_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(3000)  # Let results load
    print(f"[+] Search results loaded")


async def click_first_result(page):
    """Click the first profile result"""
    # Find the first profile link in search results
    first_link = await page.query_selector("a.app-aware-link[href*='/in/']")
    if not first_link:
        print("[-] No profile results found")
        return None

    profile_url = await first_link.get_attribute("href")
    print(f"[+] Found profile: {profile_url}")
    await first_link.click()
    await page.wait_for_timeout(3000)
    return profile_url


async def extract_profile_data(page):
    """Extract all profile data using JavaScript"""
    data = await page.evaluate("""
    () => {
        const result = {
            name: '',
            headline: '',
            location: '',
            followers: '',
            connections: '',
            about: '',
            experience: [],
            education: [],
            skills: [],
            contact_info: {},
            url: window.location.href,
            scraped_at: new Date().toISOString()
        };

        // Name & headline
        const nameEl = document.querySelector('h1');
        if (nameEl) result.name = nameEl.innerText.trim();

        const headlineEl = document.querySelector('.text-body-medium');
        if (headlineEl) result.headline = headlineEl.innerText.trim();

        // Location
        const locationEl = document.querySelector('.text-body-small.inline.t-black--light.break-words');
        if (locationEl) result.location = locationEl.innerText.trim();

        // About section
        const aboutEl = document.querySelector('#about-section');
        if (aboutEl) result.about = aboutEl.innerText.trim();

        // Experience
        document.querySelectorAll('#experience-section li, .experience-section li').forEach(el => {
            const title = el.querySelector('h3, .t-16')?.innerText?.trim() || '';
            const company = el.querySelector('.t-14, .pv-entity__secondary-title')?.innerText?.trim() || '';
            const duration = el.querySelector('.t-14.t-black--light, .pv-entity__date-range')?.innerText?.trim() || '';
            if (title || company) {
                result.experience.push({ title, company, duration });
            }
        });

        // Education
        document.querySelectorAll('#education-section li, .education-section li').forEach(el => {
            const school = el.querySelector('h3, .t-16')?.innerText?.trim() || '';
            const degree = el.querySelector('.t-14, .pv-entity__secondary-title')?.innerText?.trim() || '';
            const years = el.querySelector('.t-14.t-black--light')?.innerText?.trim() || '';
            if (school || degree) {
                result.education.push({ school, degree, years });
            }
        });

        // Followers/connections
        const allText = document.body.innerText;
        const followerMatch = allText.match(/([\\d,]+)\\s*followers?/);
        if (followerMatch) result.followers = followerMatch[1];
        const connectionMatch = allText.match(/([\\d,]+)\\s*connections?/);
        if (connectionMatch) result.connections = connectionMatch[1];

        return result;
    }
    """)
    return data


async def scroll_and_load_posts(page):
    """Scroll down to load posts"""
    print("[*] Scrolling to load posts...")
    for i in range(5):
        await page.evaluate(f"window.scrollBy(0, {1500})")
        await page.wait_for_timeout(1500)
    print("[+] Posts loaded")


async def take_screenshots(page, profile_dir):
    """Take profile and full-page screenshots"""
    # Profile screenshot (visible area)
    profile_shot = profile_dir / "profile_screenshot.png"
    await page.screenshot(path=str(profile_shot), full_page=False)
    print(f"[+] Profile screenshot: {profile_shot}")

    # Full page screenshot
    full_shot = profile_dir / "full_page.png"
    await page.screenshot(path=str(full_shot), full_page=True)
    print(f"[+] Full page screenshot: {full_shot}")


async def extract_post_images(page, profile_dir):
    """Extract URLs of post images"""
    image_urls = await page.evaluate("""
    () => {
        const images = [];
        document.querySelectorAll('img[src*="media.licdn.com"]').forEach(img => {
            const src = img.src;
            if (src && !src.includes('profile') && !src.includes('emoji')) {
                images.push(src);
            }
        });
        return [...new Set(images)];
    }
    """)

    media_dir = profile_dir / "media"
    media_dir.mkdir(exist_ok=True)

    print(f"[*] Found {len(image_urls)} post images")
    for i, url in enumerate(image_urls[:10]):  # Max 10
        try:
            img_path = media_dir / f"post_{i+1}.png"
            # Open image in new tab and screenshot
            new_page = await page.context.new_page()
            await new_page.goto(url, wait_until="domcontentloaded")
            await new_page.screenshot(path=str(img_path))
            await new_page.close()
            print(f"  [+] Saved: {img_path}")
        except Exception as e:
            print(f"  [-] Failed to save image {i+1}: {e}")

    return image_urls


def save_profile(data, profile_dir, image_count=0):
    """Save profile data as JSON and readable summary"""
    # JSON
    json_path = profile_dir / "profile.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print(f"[+] Saved: {json_path}")

    # Readable summary
    summary_path = profile_dir / "summary.txt"
    with open(summary_path, "w", encoding="utf-8") as f:
        f.write(f"# LinkedIn Profile: {data.get('name', 'Unknown')}\n\n")
        f.write(f"**Headline:** {data.get('headline', 'N/A')}\n")
        f.write(f"**Location:** {data.get('location', 'N/A')}\n")
        f.write(f"**Followers:** {data.get('followers', 'N/A')}\n")
        f.write(f"**Connections:** {data.get('connections', 'N/A')}\n")
        f.write(f"**Profile URL:** {data.get('url', 'N/A')}\n")
        f.write(f"**Scraped:** {data.get('scraped_at', 'N/A')}\n\n")

        if data.get('about'):
            f.write(f"## About\n{data['about']}\n\n")

        if data.get('experience'):
            f.write("## Experience\n")
            for exp in data['experience']:
                f.write(f"- **{exp['title']}** at {exp['company']} ({exp['duration']})\n")
            f.write("\n")

        if data.get('education'):
            f.write("## Education\n")
            for edu in data['education']:
                f.write(f"- **{edu['school']}** - {edu['degree']} ({edu['years']})\n")
            f.write("\n")

        f.write(f"## Media\n{image_count} post images saved to media/ folder\n")

    print(f"[+] Saved: {summary_path}")


async def scrape_by_name(name, full=False):
    """Full scrape by searching for a name"""
    p, browser, page = await connect_to_chrome()

    try:
        await search_linkedin(page, name)
        profile_url = await click_first_result(page)
        if not profile_url:
            return

        data = await extract_profile_data(page)

        if full:
            await scroll_and_load_posts(page)
            await take_screenshots(page, None)  # Will set dir below
            image_urls = await extract_post_images(page, None)

        # Create output folder
        slug = name.lower().replace(" ", "_").replace("/", "_")
        profile_dir = OUTPUT_DIR / slug
        profile_dir.mkdir(exist_ok=True)
        media_dir = profile_dir / "media"
        media_dir.mkdir(exist_ok=True)

        if full:
            # Re-take screenshots with correct dir
            profile_shot = profile_dir / "profile_screenshot.png"
            await page.screenshot(path=str(profile_shot), full_page=False)
            full_shot = profile_dir / "full_page.png"
            await page.screenshot(path=str(full_shot), full_page=True)

            image_urls = await extract_post_images(page, profile_dir)
            data['media_count'] = len(image_urls)

        save_profile(data, profile_dir, data.get('media_count', 0))
        print(f"\n[+] Done! Profile saved to: {profile_dir}")

    finally:
        # Don't close browser - it's the user's Chrome
        await p.stop()


async def scrape_by_url(url, full=False):
    """Scrape a specific LinkedIn profile URL"""
    p, browser, page = await connect_to_chrome()

    try:
        print(f"[*] Navigating to: {url}")
        await page.goto(url, wait_until="domcontentloaded")
        await page.wait_for_timeout(3000)

        data = await extract_profile_data(page)

        if full:
            await scroll_and_load_posts(page)

        # Create output folder from URL
        slug = url.rstrip("/").split("/")[-1]
        profile_dir = OUTPUT_DIR / slug
        profile_dir.mkdir(exist_ok=True)
        media_dir = profile_dir / "media"
        media_dir.mkdir(exist_ok=True)

        if full:
            profile_shot = profile_dir / "profile_screenshot.png"
            await page.screenshot(path=str(profile_shot), full_page=False)
            full_shot = profile_dir / "full_page.png"
            await page.screenshot(path=str(full_shot), full_page=True)
            image_urls = await extract_post_images(page, profile_dir)
            data['media_count'] = len(image_urls)

        save_profile(data, profile_dir, data.get('media_count', 0))
        print(f"\n[+] Done! Profile saved to: {profile_dir}")

    finally:
        await p.stop()


def main():
    parser = argparse.ArgumentParser(description="LinkedIn Profile Scraper via Chrome CDP")
    parser.add_argument("name", nargs="?", help="Name to search for on LinkedIn")
    parser.add_argument("--url", help="Direct LinkedIn profile URL")
    parser.add_argument("--full", action="store_true", help="Full scrape: posts, screenshots, media")
    args = parser.parse_args()

    if args.url:
        asyncio.run(scrape_by_url(args.url, args.full))
    elif args.name:
        asyncio.run(scrape_by_name(args.name, args.full))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
